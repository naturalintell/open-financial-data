"""Shared building blocks for fetchers that read SEC EDGAR and the SEC data pages.

    from ofd.kit import edgar

Pure functions (no network, unit-tested in ``tests/test_kit_edgar.py``):

    current_quarter(today=None)              -> (year, quarter)
    quarters_newest_first(start, today=None) -> iterator of (year, quarter), newest first, down to ``start``
    parse_form_index(text)                   -> rows of a fixed-width ``form.idx`` (column shift handled)
    form_matches(form, prefixes, forms)      -> whether a form type is wanted
    matching_lines(text, forms)              -> index lines of the given form types (regex, long-name tolerant)
    candidate_urls(template, start)          -> one data-set URL per quarter, newest first
    page_urls(html, page_url, pattern)       -> absolute URLs of the hrefs on a page that match a pattern

Network calls (all through ``ofd.http``, which adds the contact address sec.gov asks for):

    form_index_text(year, quarter)           -> the quarter's form index as text (form.gz, then form.idx)
    daily_form_lines(year, quarter, forms)   -> matching lines read from the per-day indexes
    quarter_form_lines(year, quarter, forms, out_dir)
                                             -> matching lines of one quarter, cached under ``out_dir/index/``
    filing_rows(year, quarter, forms)        -> rows of one quarter for the folder-style fetchers
    save_filing_folder(row, out_dir)         -> one filing's text documents saved into a folder
    page_links(page_url, pattern)            -> links on an SEC page
    save_download(url, out_dir, max_bytes)   -> download one file unless it is already on disk
    sample_zip_tables(z, dest_dir, limit, suffixes, name_prefix)
                                             -> the first rows of each table of a remote zip

Whole fetchers, one per layout. Each returns ``{"files": [...], "records": n, "notes": "..."}`` like ``fetch``:

    fetch_submissions_by_prefix(...)         every filing whose form type starts with a prefix, as ``.txt``
    fetch_submissions_by_form(...)           every filing of exact form types, with a ``.tsv`` index per quarter
    fetch_form_reports(...)                  as above, with a cached index and the daily-index fallback
    fetch_filing_folders(...)                every text document of each filing folder (Regulation A style)
    fetch_zip_pages(...)                     SEC data-set zips listed on a page, with a generated fallback
    fetch_page_files(...)                    data files linked on a page, chosen by a ``select`` function
    fetch_linked_files(...)                  every link on a page that matches a pattern
"""

from __future__ import annotations

import datetime as dt
import functools
import gzip
import io
import json
import re
from html import unescape
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple, Union
from urllib.parse import urljoin

from .. import config, http

PathLike = Union[str, Path]
Quarter = Tuple[int, int]

ARCHIVES = "https://www.sec.gov/Archives/"
FULL_INDEX = "https://www.sec.gov/Archives/edgar/full-index/%d/QTR%d/"
DAILY_INDEX = "https://www.sec.gov/Archives/edgar/daily-index/%d/QTR%d/"
FOLDER = "https://www.sec.gov/Archives/edgar/data/%s/%s/"
NOT_PUBLISHED = (404,)  # a file that does not exist. A 403 means we are refused or rate-limited, and must not look like "nothing there".

# A form.idx line: form type, company (may be long), CIK, date filed, path. Tolerates names that run into the CIK column.
FORM_ROW = re.compile(r"^(\S+)\s+(.+?)\s+(\d+)\s+(\d{4}-\d{2}-\d{2}|\d{8})\s+(edgar/\S+)\s*$")
# Links to files on the SEC "data" pages.
FILE_HREF = re.compile(r'href="((?:https://www\.sec\.gov)?/(?:files|divisions)/[^"#?]+\.(?:csv|xml|zip|txt|pdf))"', re.I)
ANY_HREF = re.compile(r'href="([^"]+)"', re.I)
ZIP_HREF = re.compile(r'href=["\']([^"\']+\.zip)["\']', re.I)
TEXT_DOC = re.compile(r"\.(htm|html|txt|xml)$", re.I)
MAX_DOC_BYTES = 8_000_000  # per document in a filing folder; larger ones are almost always embedded binaries
TABLE_SUFFIXES = (".tsv", ".txt", ".csv")


# ---------------------------------------------------------------- quarters


def not_published(status: Optional[int], year: int, quarter: int, today: Optional[dt.date] = None) -> bool:
    """Whether an HTTP ``status`` for one quarter's index means "not published".

    Only 404 does, with one exception: sec.gov answers 403 for the index of the running quarter (and any
    later one) before it has been built. A 403 for a past quarter is a refusal and must raise.
    """
    return status == 404 or (status == 403 and (year, quarter) >= current_quarter(today))


def current_quarter(today: Optional[dt.date] = None) -> Quarter:
    """The (year, quarter) that ``today`` (default: today's date) falls in."""
    today = today or dt.date.today()
    return today.year, (today.month - 1) // 3 + 1


def quarters_newest_first(start: Quarter, today: Optional[dt.date] = None) -> Iterator[Quarter]:
    """Yield (year, quarter) from the current quarter back to ``start`` inclusive, newest first."""
    y, q = current_quarter(today)
    while (y, q) >= start:
        yield y, q
        q -= 1
        if q == 0:
            y, q = y - 1, 4


# ---------------------------------------------------------------- pure parsing


def parse_form_index(text: str) -> Iterator[Dict[str, str]]:
    """Yield ``{form, company, cik, date, path}`` for each row of a fixed-width EDGAR ``form.idx``.

    Column offsets are read from the ``Form Type  Company Name  CIK  Date Filed  File Name`` header.
    Recent indexes pad the form column wider than the header, which shifts every other column to
    the right; the file name always starts at the last ``edgar/data/``, so the shift is that
    position minus the header's ``File Name`` offset. Raises ValueError when there is no header.
    """
    lines = text.splitlines()
    head = next((i for i, ln in enumerate(lines) if ln.startswith("Form Type")), None)
    if head is None:
        raise ValueError("no 'Form Type' header line: not a form index")
    h = lines[head]
    c_name, c_cik, c_date, c_file = h.index("Company Name"), h.index("CIK"), h.index("Date Filed"), h.index("File Name")
    for ln in lines[head + 2 :]:
        at = ln.rfind("edgar/data/")
        if at < 0:
            continue
        s = at - c_file  # shift of every column after the form type
        yield {
            "form": ln[: c_name + s].strip(),
            "company": ln[c_name + s : c_cik + s].strip(),
            "cik": ln[c_cik + s : c_date + s].strip(),
            "date": ln[c_date + s : at].strip(),
            "path": ln[at:].strip(),
        }


def form_matches(form: str, prefixes: Sequence[str] = (), forms: Sequence[str] = ()) -> bool:
    """True when the form type equals one of ``forms`` or starts with one of ``prefixes``."""
    form = form.strip()
    return form in forms or form.startswith(tuple(prefixes))


@functools.lru_cache(maxsize=32)
def _forms_row(forms: frozenset) -> re.Pattern[str]:
    names = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
    return re.compile(r"^(%s)\s+(.+?)\s+(\d+)\s+(\d{4}-\d{2}-\d{2}|\d{8})\s+(edgar/\S+)\s*$" % names)


def form_row(line: str, forms: Iterable[str]) -> Optional[re.Match[str]]:
    """The ``FORM_ROW`` match of an index line whose form type is one of ``forms``, else None.

    Groups are form, company, CIK, date filed and path. Form types that contain a space (``SC 13D``,
    ``NT 10-K``) match; a form type is never a prefix of a longer one (``10-K`` does not match ``10-K405``).
    """
    forms = frozenset(forms)
    return _forms_row(forms).match(line) if forms else None


def matching_lines(text: str, forms: Iterable[str]) -> List[str]:
    """Index lines whose form type is one of ``forms`` (``form.idx`` layout, any column widths)."""
    forms = frozenset(forms)
    return [line for line in text.splitlines() if form_row(line, forms)]


def candidate_urls(template: str, start: Quarter, today: Optional[dt.date] = None) -> List[str]:
    """One URL per quarter, newest first, from a template with ``%d`` for the year and ``%d`` for the quarter."""
    return [template % (y, q) for y, q in quarters_newest_first(start, today)]


def page_urls(html: str, page_url: str, pattern: str) -> List[str]:
    """Absolute URLs of every href in ``html`` that matches ``pattern``, in page order, de-duplicated."""
    seen, out = set(), []
    for h in ANY_HREF.findall(html):
        if not re.search(pattern, h, re.I):
            continue
        url = urljoin(page_url, h.replace(" ", ""))
        if url not in seen:
            seen.add(url)
            out.append(url)
    return out


def index_row(line: str, forms: Iterable[str]) -> Optional[Dict[str, str]]:
    """One ``{form, company, cik, date, path}`` from a form.idx line of one of ``forms``, else None."""
    form = line[:12].strip()
    if form not in forms:
        return None
    m = re.search(r"(\d{4}-\d{2}-\d{2})\s+(edgar/data/(\d+)/(\S+))\s*$", line)
    if not m:
        return None
    return {
        "form": form,
        "company": line[12 : m.start()].rsplit(None, 1)[0].strip(),
        "cik": m.group(3),
        "date": m.group(1),
        "path": m.group(2),
    }


# ---------------------------------------------------------------- network: indexes


def form_index_text(year: int, quarter: int, formats: Sequence[str] = ("form.gz", "form.idx"), timeout: Optional[float] = None) -> str:
    """The text of one quarter's form index, trying each of ``formats`` in turn.

    A 404 (or the running quarter's 403, see ``not_published``) moves on to the next format; the last one
    raises ``http.FetchError``.
    """
    base = FULL_INDEX % (year, quarter)
    kw: Dict[str, Any] = {} if timeout is None else {"timeout": timeout}
    for i, name in enumerate(formats):
        try:
            raw = http.get(base + name, **kw).content
        except http.FetchError as e:
            if not not_published(e.status, year, quarter) or i == len(formats) - 1:
                raise
            continue
        if name.endswith(".gz"):
            try:
                return gzip.decompress(raw).decode("latin-1")
            except OSError:
                pass  # the server already decoded it
        return raw.decode("latin-1")
    raise ValueError("no index formats given")


def daily_form_lines(year: int, quarter: int, forms: Iterable[str]) -> List[str]:
    """Matching lines from the per-day ``form.YYYYMMDD.idx`` files of a quarter.

    The fallback for quarters whose full-index file is empty (the 2012 Q2-Q4 ``form.gz`` files hold only
    a header): the day files are listed in the quarter's ``daily-index/.../index.json``.
    """
    base = DAILY_INDEX % (year, quarter)
    try:
        listing = http.get_json(base + "index.json", timeout=120)
    except http.FetchError as e:
        if not_published(e.status, year, quarter):
            return []
        raise
    names = sorted(i["name"] for i in listing["directory"]["item"] if re.match(r"form\.\d{8}\.idx$", i["name"]))
    rows: List[str] = []
    for n in names:
        rows += matching_lines(http.get(base + n, timeout=300).content.decode("latin-1"), forms)
    return rows


def quarter_form_lines(year: int, quarter: int, forms: Iterable[str], out_dir: Path) -> List[str]:
    """Matching index lines for one quarter, cached under ``out_dir/index/``.

    Only the matching lines are cached (a full index is about 40 MB a quarter). The running quarter
    keeps growing, so it is never cached. A missing or header-only index falls back to the daily files.
    Nothing is cached when no real index was read and the daily files gave nothing, and a refusal (403 for
    a past quarter) raises instead of looking like an empty quarter.
    """
    forms = set(forms)
    cache = out_dir / "index" / ("rows_%dQ%d.txt" % (year, quarter))
    if cache.exists():
        return cache.read_text(encoding="utf-8", errors="replace").splitlines()
    try:
        text = form_index_text(year, quarter, formats=("form.gz",), timeout=300)
    except http.FetchError as e:
        if not not_published(e.status, year, quarter):
            raise
        text = ""
    rows = matching_lines(text, forms)
    real_index = len(text) >= 5000
    if not rows and not real_index:  # missing or header-only index
        rows = daily_form_lines(year, quarter, forms)
    if (year, quarter) != current_quarter() and (rows or real_index):
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text("\n".join(rows), encoding="utf-8")
    return rows


def filing_rows(year: int, quarter: int, forms: Iterable[str]) -> List[Dict[str, str]]:
    """Rows of one quarter's ``form.idx`` for the given form types; ``[]`` when the quarter is not published."""
    try:
        text = http.get_text(FULL_INDEX % (year, quarter) + "form.idx")
    except http.FetchError as e:
        if not_published(e.status, year, quarter):
            return []
        raise
    forms = set(forms)
    rows = (index_row(line, forms) for line in text.splitlines())
    return [r for r in rows if r]


# ---------------------------------------------------------------- network: filings and pages


def safe_name(name: Any) -> bool:
    """Whether a file name taken from remote JSON is a plain name, safe in a path and a URL."""
    return isinstance(name, str) and bool(name) and "/" not in name and "\\" not in name and ".." not in name and name == Path(name).name


def save_filing_folder(row: Dict[str, str], out_dir: Path) -> Tuple[Path, int]:
    """Save the text documents (htm, html, txt, xml) of one filing into ``out_dir/<cik>_<accession>/``.

    Reads the filing folder's ``index.json``, skips index pages, writes via a ``.part`` folder so an
    interrupted run leaves nothing half-done, and records the index row as ``_filing.json``.
    Returns (folder, documents downloaded); an existing folder is skipped.
    """
    acc = Path(row["path"]).stem  # 0001234567-26-000123
    folder = out_dir / ("%s_%s" % (row["cik"], acc))
    if folder.exists():
        return folder, 0
    base = FOLDER % (row["cik"], acc.replace("-", ""))
    listing = http.get_json(base + "index.json")
    tmp = folder.with_name(folder.name + ".part")
    tmp.mkdir(parents=True, exist_ok=True)
    n = 0
    for item in listing.get("directory", {}).get("item", []):
        name = item.get("name", "")
        if not safe_name(name) or not TEXT_DOC.search(name) or name.endswith("-index.htm") or name.endswith("-index-headers.html"):
            continue
        try:
            http.download(base + name, tmp / name, max_bytes=MAX_DOC_BYTES)
            n += 1
        except http.FetchError as e:
            if e.status not in NOT_PUBLISHED:
                raise
    (tmp / "_filing.json").write_text(json.dumps(row), encoding="utf-8")
    tmp.rename(folder)
    return folder, n


def page_links(page_url: str, pattern: str) -> List[str]:
    """Absolute URLs of every href on an SEC page that matches ``pattern`` (see ``page_urls``)."""
    return page_urls(http.get_text(page_url), page_url, pattern)


def save_download(url: str, out_dir: PathLike, max_bytes: Optional[int] = None) -> Path:
    """Download ``url`` into ``out_dir`` under its own file name, unless that file is already there."""
    dest = Path(out_dir) / url.rsplit("/", 1)[-1]
    if not dest.exists():
        http.download(url, dest, max_bytes=max_bytes)
    return dest


def sample_zip_tables(
    z: Any, dest_dir: Path, limit: int, suffixes: Sequence[str] = TABLE_SUFFIXES, name_prefix: str = ""
) -> Tuple[List[str], int]:
    """Write the header and first ``limit`` rows of each table member of an open zip into ``dest_dir``.

    Members are matched by ``suffixes`` (case-insensitive). Returns (files written, rows written).
    """
    files: List[str] = []
    rows = 0
    for member in z.namelist():
        if not member.lower().endswith(tuple(suffixes)):
            continue
        dest = dest_dir / (name_prefix + Path(member).name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += 1
        files.append(str(dest))
    return files, rows


# ---------------------------------------------------------------- whole fetchers


def fetch_submissions_by_prefix(
    out_dir: PathLike,
    limit: Optional[int],
    start: Quarter,
    prefixes: Sequence[str] = (),
    forms: Sequence[str] = (),
    sample_bytes: int = 400_000,
) -> Dict[str, Any]:
    """Download the complete submission text of every filing whose form type matches, quarter by quarter.

    Reads each quarter's form index (``form.gz``, else ``form.idx``), keeps rows whose form type is in
    ``forms`` or starts with one of ``prefixes`` and whose path ends in ``.txt``, and saves each as
    ``<out_dir>/<year>/QTR<q>/<accession>.txt``. A full run also writes ``index.jsonl`` per quarter and
    resumes (existing files are skipped). Sample mode (``limit=N``) takes the first N matches of the newest
    quarter that has an index and cuts each file at ``sample_bytes``.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, quarters, skipped = [], 0, 0, 0
    for y, q in quarters_newest_first(start):
        try:
            text = form_index_text(y, q)
        except http.FetchError as e:
            if not_published(e.status, y, q):  # quarter not published yet
                continue
            raise
        rows = [r for r in parse_form_index(text) if form_matches(r["form"], prefixes, forms) and r["path"].endswith(".txt")]
        qdir = out_dir / str(y) / ("QTR%d" % q)
        qdir.mkdir(parents=True, exist_ok=True)
        if limit is None:
            meta = qdir / "index.jsonl"
            meta.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        for r in rows:
            if limit is not None and n >= limit:
                break
            dest = qdir / (r["path"].rsplit("/", 1)[-1])
            if not dest.exists():
                try:
                    http.download(ARCHIVES + r["path"], dest, max_bytes=sample_bytes if limit is not None else None, resume=limit is None)
                except http.FetchError as e:
                    # 404: filing withdrawn or path stale. 5xx after the client's retries: the server fails on this one
                    # file, so skip it (a later run tries again). A 403 means we are being blocked, so stop.
                    if e.status == 404 or (e.status or 0) >= 500:
                        skipped += 1
                        continue
                    raise
            files.append(str(dest))
            n += 1
        quarters += 1
        if limit is not None and n >= limit:  # sample: walk back quarters only until enough filings
            break
    notes = "%d quarter(s); sample files cut at %d KB; %d filing(s) skipped (404 or server error)" % (quarters, sample_bytes // 1000, skipped)
    return {"files": files[:20], "records": n, "notes": notes}


def fetch_submissions_by_form(
    out_dir: PathLike, limit: Optional[int], start: Quarter, forms: Iterable[str], sample_bytes: int = 1_500_000
) -> Dict[str, Any]:
    """Download the complete submission text of every filing of the exact ``forms``, quarter by quarter.

    Reads ``form.idx`` of each quarter and keeps the matching rows as ``idx/<year>Q<q>.tsv`` (columns form,
    company, cik, date, file; a past quarter's tsv is reused on later runs). Filings are saved under
    ``filings/<year>Q<q>/``. Sample mode (``limit=N``) takes the first N filings of the newest quarter that
    has any, cut at ``sample_bytes``; a full run skips files already on disk.
    """
    forms = set(forms)
    keys = ("form", "company", "cik", "date", "file")
    out_dir = Path(out_dir)
    (out_dir / "idx").mkdir(parents=True, exist_ok=True)
    files, nfil = [], 0
    for y, q in quarters_newest_first(start):
        tag = "%dQ%d" % (y, q)
        idx_path = out_dir / "idx" / (tag + ".tsv")
        try:
            if idx_path.exists() and limit is None and (y, q) != current_quarter():  # the running quarter keeps growing
                lines = idx_path.read_text(encoding="utf-8").splitlines()
                rows = [dict(zip(keys, ln.split("\t"))) for ln in lines]
            else:
                parsed = (r for r in parse_form_index(form_index_text(y, q, formats=("form.idx",))) if r["form"] in forms)
                rows = [{"form": r["form"], "company": r["company"], "cik": r["cik"], "date": r["date"], "file": r["path"]} for r in parsed]
                idx_path.write_text("".join("\t".join(r.values()) + "\n" for r in rows), encoding="utf-8")
        except http.FetchError as e:
            if not_published(e.status, y, q):  # quarter not indexed yet (EDGAR builds the index after the quarter starts)
                continue
            raise
        files.append(str(idx_path))
        if limit is not None:
            for r in rows[:limit]:
                dest = out_dir / "filings" / tag / r["file"].rsplit("/", 1)[-1]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(http.get(ARCHIVES + r["file"], max_bytes=sample_bytes).content)
                files.append(str(dest))
                nfil += 1
            if nfil:
                break  # sample mode: one quarter is enough
            continue
        for r in rows:
            dest = out_dir / "filings" / tag / r["file"].rsplit("/", 1)[-1]
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                http.download(ARCHIVES + r["file"], dest)
            except http.FetchError as e:
                if e.status != 404:
                    raise
                continue
            nfil += 1
    return {"files": files[:20], "records": nfil, "notes": "%d filings of forms %s" % (nfil, ", ".join(sorted(forms)))}


def fetch_form_reports(out_dir: PathLike, limit: Optional[int], start: Quarter, forms: Iterable[str]) -> Dict[str, Any]:
    """Download every filing of the exact ``forms`` as its complete submission text, newest quarter first.

    Uses ``quarter_form_lines`` (cached matching rows, daily-index fallback) and saves each filing as
    ``<form>/<year>Q<q>/<accession>.txt``. Needs OFD_CONTACT. Sample mode (``limit=N``) takes the N newest
    matching filings; a full run is resumable.
    """
    config.require("OFD_CONTACT", "SEC hosts need a contact email in the User-Agent. Add OFD_CONTACT=you@example.com to .env.")
    forms = set(forms)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for y, q in quarters_newest_first(start):
        if limit is not None and n >= limit:
            break
        for line in quarter_form_lines(y, q, forms, out_dir):
            m = form_row(line, forms)
            if not m:
                continue
            form, _company, _cik, _filed, path = m.groups()
            dest = out_dir / form.replace("/", "_") / ("%dQ%d" % (y, q)) / path.rsplit("/", 1)[-1]
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                http.download(ARCHIVES + path, dest, retries=2)
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                break
    return {"files": files[:50], "records": n, "notes": "%d filings downloaded" % n}


def fetch_filing_folders(out_dir: PathLike, limit: Optional[int], start: Quarter, forms: Iterable[str]) -> Dict[str, Any]:
    """Download the text documents of every filing of the exact ``forms`` (see ``save_filing_folder``).

    Sample mode (``limit=N``) takes the first N filings of the newest quarter that has any; a full run
    skips filing folders already on disk.
    """
    forms = set(forms)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: List[str] = []
    filings = 0
    for y, q in quarters_newest_first(start):
        rows = filing_rows(y, q, forms)
        if not rows:
            continue
        for row in rows:
            folder, _n = save_filing_folder(row, out_dir)
            files.extend(str(p) for p in sorted(folder.iterdir()))
            filings += 1
            if limit is not None and filings >= limit:
                return {"files": files[:60], "records": filings, "notes": "newest quarter %dQ%d" % (y, q)}
        if limit is not None:
            break
    return {"files": files[:60], "records": filings, "notes": "%d filings" % filings}


def fetch_zip_pages(
    out_dir: PathLike, limit: Optional[int], page: str, suffix: str, candidate_template: str, candidates_start: Quarter
) -> Dict[str, Any]:
    """Download the data-set zips linked on an SEC page, or sample the newest one.

    Zip links whose address contains ``suffix`` are read from ``page`` (newest first). If none are found,
    ``candidate_urls(candidate_template, candidates_start)`` is tried instead. Sample mode (``limit=N``)
    reads only the newest published zip through HTTP Range requests and keeps N rows of each table; a full
    run saves every zip as published (resumable).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls: List[str] = []
    for h in ZIP_HREF.findall(http.get_text(page)):
        if suffix in h.lower():
            u = urljoin(page, h)
            if u not in urls:
                urls.append(u)
    urls = urls or candidate_urls(candidate_template, candidates_start)
    files: List[str] = []
    rows = n = 0
    for url in urls:
        name = url.rsplit("/", 1)[-1]
        if limit is None:
            dest = out_dir / name
            try:
                if not dest.exists():
                    http.download(url, dest)
            except http.FetchError as e:
                if e.status in NOT_PUBLISHED:  # candidate period not published
                    continue
                raise
            files.append(str(dest))
            n += 1
            continue
        try:
            z = http.open_remote_zip(url)
        except http.FetchError as e:
            if e.status in NOT_PUBLISHED:
                continue
            raise
        got, count = sample_zip_tables(z, out_dir, limit, name_prefix=name[:-4] + "__")
        files += got
        rows += count
        n += 1
        break  # sample mode: newest archive is enough
    return {"files": files[:20], "records": rows, "notes": "%d zip(s)" % n}


def fetch_page_files(
    out_dir: PathLike,
    limit: Optional[int],
    page: str,
    select: Callable[[List[str]], List[str]],
    sample_max_bytes: int = 20_000_000,
) -> Dict[str, Any]:
    """Download the data files linked on an SEC page, as chosen by ``select``.

    ``select`` gets every file link on the page (``FILE_HREF``, absolute, page order) and returns the ones
    to keep. Sample mode (``limit=N``) takes the first N, each cut at ``sample_max_bytes``; a full run is
    resumable. ``records`` counts lines of text files and one per other file.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls: List[str] = []
    for m in FILE_HREF.findall(http.get_text(page)):
        u = m if m.startswith("http") else "https://www.sec.gov" + m
        if u not in urls:
            urls.append(u)
    links = select(urls)
    if not links:
        raise RuntimeError("no download links found on %s (page layout changed?)" % page)
    files, records = [], 0
    for url in links:
        if limit is not None and len(files) >= limit:
            break
        dest = out_dir / url.rsplit("/", 1)[-1]
        if not dest.exists():
            if limit is not None:
                dest.write_bytes(http.get(url, max_bytes=sample_max_bytes).content)
            else:
                http.download(url, dest)
        files.append(str(dest))
        records += dest.read_bytes().count(b"\n") if dest.suffix.lower() in (".csv", ".txt", ".xml") else 1
    return {
        "files": files[:40],
        "records": records,
        "notes": "%d of %d listed files (records = lines for text files, 1 per zip/pdf)" % (len(files), len(links)),
    }


def fetch_linked_files(out_dir: PathLike, limit: Optional[int], page: str, pattern: re.Pattern[str]) -> Dict[str, Any]:
    """Download every file linked on ``page`` whose href matches ``pattern`` (group 1 is the link).

    Needs OFD_CONTACT. Sample mode (``limit=N``) takes the first N links (newest first as listed); files
    already on disk are skipped and a 404 is passed over.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not config.get("OFD_CONTACT"):
        config.require("OFD_CONTACT", "SEC requires a contact e-mail in the User-Agent; see manual_setup in source.json")
    seen, urls = set(), []
    for m in pattern.finditer(http.get_text(page)):
        u = urljoin(page, unescape(m.group(1)))
        if u not in seen:
            seen.add(u)
            urls.append(u)
    files, total = [], 0
    for u in urls[: limit if limit else None]:
        dest = out_dir / u.rsplit("/", 1)[1]
        if not dest.exists():
            try:
                http.download(u, dest)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d of %d linked files, %d bytes" % (len(files), len(urls), total)}

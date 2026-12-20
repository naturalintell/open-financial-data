"""Common Crawl helpers for "read these websites out of the crawl" sources.

    from ofd.kit import commoncrawl

    hosts = {...}                                        # registrable domains, from a registry the fetcher reads
    commoncrawl.fetch_hosts(out_dir, limit, build_hosts)  # the whole fetch() of a crawl-* source

The pipeline: host list, then the Common Crawl static index (``cluster.idx`` and ``cdx-NNNNN.gz`` blocks, plain Range reads on
data.commoncrawl.org, no load on the index server), then one WARC record per page by byte range, then body text. For a complete
build run the same join over the columnar index (DuckDB or Athena) next to the data.

Pure parts (host and domain normalisation, SURT keys, index-line parsing, WARC parsing, HTML to text, spreading a sample) are
unit-tested; the functions that read from data.commoncrawl.org go through ``ofd.http``. Nothing runs at import time.
data.commoncrawl.org answers 503 SlowDown when asked too fast, so ranged reads back off and everything runs single-threaded.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import zlib
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .. import http, tokens

CC = "https://data.commoncrawl.org/"
IDX = CC + "cc-index/collections/%s/indexes/"
COLLINFO = "https://index.commoncrawl.org/collinfo.json"
SAMPLE_CRAWL = "CC-MAIN-2026-43"
SLD = {"co", "com", "org", "net", "gov", "edu", "ac", "or", "ne", "go", "gob", "nom", "mil"}
INDEX_FIELDS = ("url", "mime", "digest", "length", "offset", "filename", "languages")

# Elements whose text is never body text, and elements that end a line.
SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "nav", "footer", "aside", "iframe", "select", "head", "form", "button"}
BLOCK_TAGS = {
    "p",
    "div",
    "br",
    "li",
    "ul",
    "ol",
    "tr",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "section",
    "article",
    "table",
    "blockquote",
    "main",
    "dd",
    "dt",
}


# ---------------------------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------------------------


def host_of(u: Optional[str]) -> Optional[str]:
    """Normalise a website field to a lower-case host name, or None (no emails, no spaces, must contain a dot)."""
    u = (u or "").strip().strip('"')
    if not u or " " in u or "@" in u:
        return None
    if "://" not in u:
        u = "http://" + u
    try:
        h = urllib.parse.urlsplit(u).hostname
    except ValueError:
        return None
    if not h or "." not in h or re.search(r"[^a-z0-9.\-]", h.lower()):
        return None
    return h.lower()


def reg_domain(h: str) -> str:
    """Registrable domain, approximated (last two labels, three for co.uk-style second-level domains)."""
    p = h.split(".")
    if len(p) >= 3 and len(p[-1]) == 2 and p[-2] in SLD:
        return ".".join(p[-3:])
    return ".".join(p[-2:])


def surt(domain: str) -> str:
    """The SURT key of a domain: labels reversed and comma-joined (``www.example.com`` becomes ``com,example,www``)."""
    return ",".join(reversed(domain.split(".")))


def surt_bounds(domain: str) -> Tuple[str, str]:
    """``(lo, hi)`` such that index keys ``k`` with ``lo <= k < hi`` are the domain itself and its sub-domains."""
    return surt(domain) + ")", surt(domain) + "-"


def norm_url(u: str) -> str:
    """URL key for de-duplication across crawls: no scheme, no ``www.``, no fragment, no trailing slash."""
    u = re.sub(r"^https?://(www\.)?", "", u.split("#", 1)[0])
    return u.rstrip("/")


def spread(items: Sequence[Any], n: int) -> Sequence[Any]:
    """``n`` items spread evenly through ``items`` starting with the first (all of them when there are ``n`` or fewer)."""
    if len(items) <= n:
        return items
    return [items[int(i * len(items) / float(n))] for i in range(n)]


def sample_hosts(hosts: Any, n: int) -> List[str]:
    """``n`` hosts spread evenly through the sorted list (deterministic)."""
    hosts = sorted(hosts)
    if n >= len(hosts):
        return hosts
    step = len(hosts) / float(n)
    return [hosts[int(i * step)] for i in range(n)]


def blocks_for_window(
    entries: Sequence[Tuple[str, Tuple[str, int, int]]], lo: str, hi: str, max_blocks: int = 12
) -> List[Tuple[str, int, int]]:
    """From the ``cluster.idx`` lines read (``(sort key, (cdx file, offset, length))``), the blocks that can hold keys in ``[lo, hi)``.

    That is the block before the first key at or after ``lo`` (it may start inside the range) up to the last block starting before ``hi``.
    """
    i = next((k for k, e in enumerate(entries) if e[0] >= lo), len(entries))
    j = next((k for k, e in enumerate(entries) if e[0] >= hi), len(entries))
    return [e[1] for e in entries[max(i - 1, 0) : max(j, i)]][:max_blocks]


def parse_index_block(text: str, lo: str, hi: str) -> List[Dict[str, Any]]:
    """Captures of one decompressed ``cdx`` block with a key in ``[lo, hi)``: status 200, a WARC response (not robots.txt)."""
    rows = []
    for line in text.splitlines():
        k = line.split(" ", 1)[0]
        if k < lo or k >= hi:
            continue
        try:
            j = json.loads(line.split(" ", 2)[2])
        except (IndexError, ValueError):
            continue
        if j.get("status") == "200" and "/warc/" in j.get("filename", ""):
            rows.append({x: j.get(x) for x in INDEX_FIELDS})
    return rows


def parse_warc(raw: bytes) -> Tuple[str, Dict[str, str], bytes]:
    """Split one decompressed WARC response record into ``(WARC headers, lower-cased HTTP headers, body)``.

    A gzip or deflate ``Content-Encoding`` is undone; a body that does not decode is returned as it is.
    """
    wh, _, rest = raw.partition(b"\r\n\r\n")
    hh, _, body = rest.partition(b"\r\n\r\n")
    hd: Dict[str, str] = {}
    for line in hh.decode("latin-1").split("\r\n")[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            hd[k.strip().lower()] = v.strip()
    ce = hd.get("content-encoding", "").lower()
    try:
        if "gzip" in ce:
            body = gzip.decompress(body)
        elif "deflate" in ce:
            body = zlib.decompress(body)
    except Exception:
        pass
    return wh.decode("latin-1"), hd, body


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: List[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in SKIP_TAGS:
            self.skip += 1
        if tag in BLOCK_TAGS:
            self.out.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS and self.skip:
            self.skip -= 1
        if tag in BLOCK_TAGS:
            self.out.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.out.append(data)


def html_text(body: bytes, ctype: str = "") -> str:
    """Visible body text: drops scripts, menus, footers and forms, and lines shorter than four words (button labels, crumbs)."""
    m = re.search(r"charset=([\w\-]+)", ctype or "", re.I) or re.search(rb"charset=[\"']?([\w\-]+)", body[:4096], re.I)
    enc = m.group(1).decode() if m and isinstance(m.group(1), bytes) else (m.group(1) if m else "utf-8")
    try:
        s = body.decode(enc, "replace")
    except LookupError:
        s = body.decode("utf-8", "replace")
    p = _Text()
    try:
        p.feed(s)
        p.close()
    except Exception:
        pass
    lines = [re.sub(r"\s+", " ", x).strip() for x in "".join(p.out).split("\n")]
    return "\n".join(x for x in lines if len(x.split()) >= 4)


# ---------------------------------------------------------------------------------------------
# The crawl index and WARC files (network, through ofd.http)
# ---------------------------------------------------------------------------------------------


def range_bytes(url: str, first: int, last: int, tries: int = 6) -> bytes:
    """Bytes ``first..last`` of ``url``; backs off and retries when S3 answers 503 SlowDown."""
    for att in range(tries):
        try:
            return http.get(url, headers={"Range": "bytes=%d-%d" % (first, last)}, timeout=60, retries=2).content
        except http.FetchError as e:
            if att == tries - 1 or e.status in (403, 404):
                raise
            time.sleep(10 * (att + 1))
    raise AssertionError("unreachable")


def _line_at(url: str, pos: int, size: int) -> Tuple[Optional[int], Optional[str]]:
    """First complete line starting at or after byte ``pos`` of ``cluster.idx``: ``(line_start, line)``."""
    data = range_bytes(url, pos, min(size - 1, pos + 4095))
    if pos > 0:
        k = data.find(b"\n")
        if k < 0:
            return None, None
        pos += k + 1
        data = data[k + 1 :]
    e = data.find(b"\n")
    return (pos, data[:e].decode("utf-8", "replace")) if e >= 0 else (None, None)


def index_blocks(crawl: str, domain: str, max_blocks: int = 12) -> List[Tuple[str, int, int]]:
    """The ``cdx-NNNNN.gz`` blocks ``(file, offset, length)`` that can hold rows for a registrable domain and its sub-domains.

    A binary search of ``cluster.idx`` finds where the domain's keys start, then it is read forward until its keys end.
    """
    url = IDX % crawl + "cluster.idx"
    size = http.content_length(url)
    lo, hi = surt_bounds(domain)
    a, b = 0, size
    while b - a > 16384:
        mid = (a + b) // 2
        s, line = _line_at(url, mid, size)
        if line is None or s >= b:
            b = mid
        elif line.split(" ", 1)[0] < lo:
            a = s
        else:
            b = mid
    ents: List[Tuple[str, Tuple[str, int, int]]] = []
    pos, tail = a, ""
    while True:
        chunk = range_bytes(url, pos, min(size - 1, pos + 65535)).decode("utf-8", "replace")
        pos += 65536
        lines = (tail + chunk).split("\n")
        tail = lines.pop() if pos < size else ""
        if pos >= size and tail == "" and lines and lines[-1] == "":
            lines.pop()
        stop = False
        for ln in lines:
            f = ln.split("\t")
            if len(f) < 4:
                continue
            ents.append((f[0].split(" ", 1)[0], (f[1], int(f[2]), int(f[3]))))
            if ents[-1][0] >= hi:
                stop = True
                break
        if stop or pos >= size:
            break
    return blocks_for_window(ents, lo, hi, max_blocks)


def index_rows(crawl: str, domain: str, max_blocks: int = 12) -> List[Dict[str, Any]]:
    """All status-200 WARC (not robots.txt) captures of a domain and its sub-domains in one crawl."""
    lo, hi = surt_bounds(domain)
    rows: List[Dict[str, Any]] = []
    for f, off, ln in index_blocks(crawl, domain, max_blocks):
        txt = gzip.decompress(range_bytes(IDX % crawl + f, off, off + ln - 1)).decode("utf-8", "replace")
        rows += parse_index_block(txt, lo, hi)
    return rows


def warc_record(row: Dict[str, Any]) -> Tuple[str, Dict[str, str], bytes]:
    """One WARC record by byte range: ``(WARC headers, HTTP headers, body bytes)``."""
    off, ln = int(row["offset"]), int(row["length"])
    return parse_warc(gzip.decompress(range_bytes(CC + row["filename"], off, off + ln - 1)))


def pdf_text(path: Any) -> Optional[str]:
    """Text of a PDF via poppler's ``pdftotext`` if installed (optional; the raw PDF is always kept)."""
    if not shutil.which("pdftotext"):
        return None
    try:
        r = subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=60)
        return r.stdout.decode("utf-8", "replace")
    except Exception:
        return None


def crawl_ids() -> List[str]:
    """Crawl ids, newest first; the sample crawl alone when the index server is unreachable."""
    try:
        return [c["id"] for c in http.get_json(COLLINFO, timeout=60)]
    except Exception:
        return [SAMPLE_CRAWL]


def pull_pages(out_dir: Any, tag: str, rows: Sequence[Dict[str, Any]], max_html: int = 3, max_pdf: int = 1) -> List[Dict[str, Any]]:
    """Read ``max_html`` HTML and ``max_pdf`` PDF records of one host-crawl (spread evenly through its sorted URLs) from the WARCs.

    Returns per-page stats with the extracted text. PDFs are saved as ``<tag>_<i>.pdf`` under ``out_dir``.
    """
    out_dir = Path(out_dir)
    uniq: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        uniq.setdefault(r["url"], r)
    ordered = sorted(uniq.values(), key=lambda r: r["url"])
    pick = list(spread([r for r in ordered if "html" in (r.get("mime") or "").lower()], max_html))
    pick += spread([r for r in ordered if "pdf" in (r.get("mime") or "").lower()], max_pdf)
    stats: List[Dict[str, Any]] = []
    for i, r in enumerate(pick):
        is_pdf = "pdf" in (r.get("mime") or "").lower()
        try:
            wh, hd, body = warc_record(r)
        except Exception as e:  # a bad record must not stop the sample
            stats.append({"url": r["url"], "error": str(e)[:80]})
            continue
        if is_pdf:
            p = out_dir / ("%s_%d.pdf" % (tag, i))
            p.write_bytes(body)
            stats.append({"url": r["url"], "kind": "pdf", "bytes": len(body), "truncated": "WARC-Truncated" in wh, "text": pdf_text(p)})
        else:
            stats.append({"url": r["url"], "kind": "html", "bytes": len(body), "text": html_text(body, hd.get("content-type", ""))})
    return stats


def crawl_hosts(
    out_dir: Any, hosts: Sequence[str], crawls: Sequence[str], max_html: int = 3, max_pdf: int = 1
) -> Tuple[List[str], int, int, int]:
    """Index rows per (crawl, host) as JSON lines under ``index/<crawl>/``, plus page text for a few pages per host in ``pages.jsonl``.

    Crawls are given newest first and a URL already read in a newer crawl is not read again. Resumable per (crawl, host): finished
    index files are reloaded, not fetched again. Returns ``(index files written, index rows, pages with text, estimated tokens)``.
    """
    out_dir = Path(out_dir)
    files: List[str] = []
    nrows = npages = ntok = 0
    seen: Dict[str, set] = {}
    with open(out_dir / "pages.jsonl", "a", encoding="utf-8") as tf:
        for crawl in crawls:
            for h in hosts:
                dest = out_dir / "index" / crawl / (h + ".jsonl")
                sh = seen.setdefault(h, set())
                if dest.exists():
                    for ln in dest.read_text(encoding="utf-8").splitlines():
                        try:
                            sh.add(norm_url(json.loads(ln)["url"]))
                        except (ValueError, KeyError):
                            pass
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                rows = index_rows(crawl, h)
                fresh = [r for r in rows if norm_url(r["url"]) not in sh]
                sh.update(norm_url(r["url"]) for r in rows)
                dest.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
                files.append(str(dest))
                nrows += len(rows)
                for st in pull_pages(out_dir, crawl + "_" + h, fresh, max_html, max_pdf):
                    if st.get("text"):
                        tf.write(json.dumps({"crawl": crawl, "host": h, **st}, ensure_ascii=False) + "\n")
                        npages += 1
                        ntok += tokens.estimate_text(st["text"])
    return files, nrows, npages, ntok


def fetch_hosts(out_dir: Any, limit: Optional[int], build_hosts: Callable[[Path], Dict[str, Any]]) -> Dict[str, Any]:
    """The whole ``fetch()`` of a crawl-* source.

    ``build_hosts(out_dir)`` reads the registry, writes ``hosts.csv`` and returns ``{registrable domain: details}``.
    Sample mode (``limit=N``) looks up ``min(N, 12)`` hosts spread through the list in ``SAMPLE_CRAWL`` and reads up to
    3 HTML pages and 1 PDF per host. A full run covers every host in the newest ``OFD_CRAWLS`` crawls (default 4),
    up to 200 HTML pages and 50 PDFs per host-crawl.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    hosts = build_hosts(out_dir)
    if limit is not None:
        sel = sample_hosts(list(hosts), max(1, min(limit, 12)))
        crawls, mh, mp = [SAMPLE_CRAWL], 3, 1
    else:
        sel = sorted(hosts)
        crawls, mh, mp = crawl_ids()[: int(os.environ.get("OFD_CRAWLS", "4"))], 200, 50
    files, nrows, npages, ntok = crawl_hosts(out_dir, sel, crawls, mh, mp)
    files.append(str(out_dir / "hosts.csv"))
    return {
        "files": [*files, str(out_dir / "pages.jsonl")],
        "records": nrows,
        "notes": "%d registrable domains in the host list; %d looked up in %s; %d index rows, %d pages with text, about %d tokens "
        "of body text" % (len(hosts), len(sel), ",".join(crawls), nrows, npages, ntok),
    }

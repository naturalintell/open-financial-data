"""Build the Hugging Face text dataset from files that `./ofd fetch` downloaded into data/.

    python3 huggingface/build.py                  every source below that has data
    python3 huggingface/build.py fomc-documents   one or more sources
    python3 huggingface/build.py --show ecfr      print a few records of a built source

Each source becomes one config: data/_hf/data/<source>/part-NNNNN.jsonl.gz, one JSON object per document
with the same nine fields everywhere (see FIELDS). data/_hf/stats.json holds the document and character counts.

Standard library only; PDF sources need `pdftotext` (Poppler) on PATH.
"""

import argparse
import concurrent.futures as cf
import datetime as dt
import gzip
import hashlib
import json
import random
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from textkit import any_of, by, first, html_to_text, looks_like_prose, mask_emails, pdf_to_text, strip_lead, tidy, unescape

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "_hf"
CACHE = OUT / "cache"
FIELDS = ("id", "source", "doc_type", "title", "date", "author", "citation", "url", "text")
SHARD_CHARS = 26_000_000  # about 7 MB compressed per file
MIN_CHARS = 200

_MONTHS = {
    m.lower(): i
    for i, m in enumerate(
        ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], 1
    )
}
_MONTHS.update({k[:3]: v for k, v in list(_MONTHS.items())})
_MONTHS["sept"] = 9


def iso_date(s):
    """Best-effort ISO date from the formats these publishers use; '' when none is found."""
    if not s:
        return ""
    s = str(s).strip()
    m = re.search(r"(?<!\d)((?:19|20)\d\d)-(\d\d)-(\d\d)(?!\d)", s)
    if m:
        return _ymd(*m.groups())
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/((?:19|20)\d\d)\b", s)
    if m:
        return _ymd(m.group(3), m.group(1), m.group(2))
    m = re.search(r"\b([A-Za-z]{3,9})\.? (\d{1,2}),? ((?:19|20)\d\d)\b", s)
    if m and m.group(1).lower() in _MONTHS:
        return _ymd(m.group(3), _MONTHS[m.group(1).lower()], m.group(2))
    m = re.search(r"\b(\d{1,2}) ([A-Za-z]{3,9})\.? ((?:19|20)\d\d)\b", s)
    if m and m.group(2).lower() in _MONTHS:
        return _ymd(m.group(3), _MONTHS[m.group(2).lower()], m.group(1))
    m = re.search(r"(?<!\d)((?:19|20)\d\d)(\d\d)(\d\d)(?!\d)", s)
    if m:
        return _ymd(*m.groups())
    m = re.search(r"\b([A-Za-z]{3,9})\.? ((?:19|20)\d\d)\b", s)
    if m and m.group(1).lower() in _MONTHS:
        return "%s-%02d" % (m.group(2), _MONTHS[m.group(1).lower()])
    return ""


def _ymd(y, m, d):
    try:
        return dt.date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return ""


def rec(source, key, doc_type, title, date, url, text, author="", citation=""):
    return {
        "id": "%s:%s" % (source, key),
        "source": source,
        "doc_type": doc_type,
        "title": tidy(title or "").replace("\n", " "),
        "date": date or "",
        "author": tidy(author or "").replace("\n", " "),
        "citation": citation or "",
        "url": url or "",
        "text": text,
    }


def read(path):
    return Path(path).read_text(encoding="utf-8", errors="replace")


def jsonl(path):
    path = Path(path)
    if not path.exists():
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue


def pdf_texts(paths, name):
    """Yield (path, text) for many PDFs, extracting in parallel and caching the text."""
    paths = list(paths)
    with cf.ThreadPoolExecutor(8) as pool:
        yield from zip(paths, pool.map(lambda p: pdf_to_text(p, CACHE / name), paths))


# ---------------------------------------------------------------- Federal Reserve Board (federalreserve.gov)

FED = "https://www.federalreserve.gov"
_FED_DROP = any_of(
    by(cls="heading"),
    by(cls="share"),
    by(cls="shareDL"),
    by(cls="dropdown-menu"),
    by(cls="page-header"),
    by(cls="breadcrumb"),
    by(id="lastUpdate"),
    by(id="t4_nav"),
    by(cls="panel-related"),
    by(cls="watchLive"),
    by(cls="sr-only"),
)
_FED_WANT = any_of(by("div", id="article"), by("div", id="content"))
_FED_LEAD = ("Speech", "Testimony", "PDF", "Share", "Twitter", "RSS", "FEDS Notes", "Press Release", "Watch Live")


def fed_page(html):
    """(title, date, author, text) of a federalreserve.gov page in the current or the pre-2017 template."""
    title = first(r"<h3 class=.title.[^>]*>(.*?)</h3>", html) or first(r"<title>(.*?)</title>", html)
    title = re.sub(r"^(?:The Fed|Federal Reserve Board|FRB)\s*[-:–]\s*", "", title)
    date = iso_date(first(r"<p class=.article__time.[^>]*>(.*?)</p>", html))
    author = first(r"<p class=.speaker.[^>]*>(.*?)</p>", html)
    text = html_to_text(html, _FED_WANT, _FED_DROP)
    if len(text) < MIN_CHARS:
        text = html_to_text(html, by("body"), _FED_DROP)
    text = strip_lead(text, (*_FED_LEAD, title))
    text = re.sub(r"[ \t]*Return to text\b", "", text)
    text = re.sub(r"(?m)^For media inquiries.*$", "", text)
    text = tidy(text)
    for _ in range(3):  # trailing furniture, including the footer of the pre-2006 template
        text = re.sub(r"\n*(?:Return to top|Back to Top|Last Update:.*)\s*$", "", text, flags=re.I)
        text = re.sub(r"\n+(?:FOMC\n+)?Home \|[^\n]*\nAccessibility[^\n]*(?:\nTo comment on this site[^\n]*)?$", "", text)
    return title, date, author, text


def fed_speeches(src):
    index = {r["file"]: r for r in jsonl(src / "index.jsonl") if r.get("file")}
    for path in sorted(p for p in (src / "pages").glob("*.htm*") if p.suffix != ".part"):
        meta = index.get(path.name, {})
        html = read(path)
        title, date, author, text = fed_page(html)
        rel = "/" + path.name.replace("__", "/")
        venue = first(r"<p class=.location.[^>]*>(.*?)</p>", html)
        if venue and text:
            text = venue + "\n\n" + text
        yield rec(
            "fed-speeches-testimony",
            path.stem.split("__")[-1],
            "testimony" if "/testimony/" in rel else "speech",
            unescape(meta.get("title")) or title,
            iso_date(meta.get("date")) or date or iso_date(path.stem),
            FED + rel,
            text,
            author=unescape(meta.get("speaker")) or author,
        )


def fed_press_releases(src):
    kinds = {"bcreg": "banking-regulation", "enforcement": "enforcement", "monetary": "monetary-policy", "orders": "orders"}
    for path in sorted(p for p in (src / "releases").glob("*.htm*") if p.suffix != ".part"):
        title, date, _, text = fed_page(read(path))
        prefix = re.match(r"[a-z]+", path.stem)
        yield rec(
            "fed-board-press-releases",
            path.stem,
            "press-release/" + kinds.get(prefix.group(0) if prefix else "", "other"),
            title,
            date or iso_date(path.stem),
            "%s/newsevents/pressreleases/%s.htm" % (FED, path.stem),
            text,
            author="Board of Governors of the Federal Reserve System",
        )


def fed_feds_notes(src):
    for path in sorted(p for p in src.glob("*/*.htm*") if p.suffix != ".part"):
        html = read(path)
        title, date, _, text = fed_page(html)
        # The page repeats date, title and authors above the body; keep them out of the text.
        paras = text.split("\n\n")
        date = date or iso_date(paras[0]) or iso_date(path.stem)
        if iso_date(paras[0]) and len(paras[0]) < 30:
            paras.pop(0)
        title = title if title and title != "FEDS Notes" else (paras[0] if paras else "")
        if paras and paras[0].strip().lower() == title.strip().lower():
            paras.pop(0)
        names = [unescape(a) for a in re.findall(r'<meta name="citation_author" content="([^"]+)"', html)]
        title = unescape(first(r'<meta name="citation_title" content="([^"]+)"', html)) or title
        author = ", ".join(names)
        if (
            paras
            and len(paras[0]) < 400
            and ((names and names[0].split()[-1] in paras[0]) or (not names and not paras[0].rstrip().endswith((".", ":"))))
        ):
            byline = re.sub(r"\[\d+\]", "", paras.pop(0))
            author = author or byline
        yield rec(
            "fed-feds-notes-html",
            path.stem,
            "research-note",
            title,
            date,
            "%s/econres/notes/feds-notes/%s.html" % (FED, path.stem),
            "\n\n".join(paras),
            author=author,
        )


def fed_sr_letters(src):
    for path in sorted(src.glob("sr*.htm*")):
        title, date, _, text = fed_page(read(path))
        m = re.match(r"sr(\d\d)(\d+)", path.stem, re.I)
        cite = "SR %s-%d" % (m.group(1), int(m.group(2))) if m else ""
        yield rec(
            "fed-sr-letters",
            path.stem.lower(),
            "supervisory-letter",
            title or "Supervision and Regulation Letter %s" % cite,
            date or iso_date(text[:800]),
            "%s/supervisionreg/srletters/%s.htm" % (FED, path.stem),
            text,
            author="Board of Governors of the Federal Reserve System",
            citation=cite,
        )


def fed_beige_book(src):
    """One record per report: the full PDF where there is one, else the HTML page."""
    by_month = {}
    for r in jsonl(src / "index.jsonl"):
        m = re.search(r"((?:19|20)\d\d)(\d\d)(\d\d)?", r["file"].rsplit("__", 1)[-1])
        if m:
            by_month.setdefault(m.group(1) + m.group(2), []).append(r)
    pdfs = [src / r["file"] for rows in by_month.values() for r in rows if r["file"].endswith(".pdf") and (src / r["file"]).exists()]
    pdf_text = dict(pdf_texts(pdfs, "fed-beige-book"))
    for month, rows in sorted(by_month.items()):
        best = None
        for r in rows:
            path = src / r["file"]
            if not path.exists():
                continue
            if path.suffix == ".pdf":
                text, date = pdf_text.get(path, ""), iso_date(path.stem)
                if not looks_like_prose(text):
                    continue
            else:
                _, date, _, text = fed_page(read(path))
            if best is None or len(text) > len(best[0]):
                best = (text, date or best[1] if best else date, r["url"])
            elif date and not best[1]:
                best = (best[0], date, best[2])
        if best:
            date = best[1] or "%s-%s-01" % (month[:4], month[4:])
            yield rec(
                "fed-beige-book",
                month,
                "beige-book",
                "Beige Book: Summary of Commentary on Current Economic Conditions by Federal Reserve District, %s" % _month_year(date),
                date,
                best[2],
                best[0],
                author="Federal Reserve System",
            )


def _month_year(iso):
    d = dt.date.fromisoformat(iso if len(iso) > 7 else iso + "-01")
    return d.strftime("%B %Y")


def _long_date(iso):
    d = dt.date.fromisoformat(iso)
    return "%s %d, %d" % (d.strftime("%B"), d.day, d.year)


_FOMC_KINDS = {
    "statement": "FOMC statement",
    "minutes": "FOMC minutes",
    "press-conference": "FOMC press conference transcript",
    "transcript": "FOMC meeting transcript",
    "conference-call": "FOMC conference call transcript",
    "memorandum-of-discussion": "FOMC memorandum of discussion",
    "historical-minutes": "FOMC historical minutes",
    "executive-committee-minutes": "FOMC executive committee minutes",
    "minutes-of-actions": "FOMC minutes of actions",
    "record-of-policy-actions": "FOMC record of policy actions",
    "bluebook": "Bluebook: Monetary Policy Alternatives",
    "greenbook": "Greenbook: Current Economic and Financial Conditions",
    "greenbook-supplement": "Greenbook supplement",
    "tealbook": "Tealbook",
    "redbook": "Redbook: Current Economic Comment by District",
    "beige-book": "Beige Book",
}
# Left out: agendas, slide decks, projection tables and unclassified files, which are not prose.


def _fomc_kind(r):
    """The fetcher names the kind from the file name; the historical archive needs a closer look."""
    name = r["file"].lower()
    for key, kind in (
        ("fomchistmin", "historical-minutes"),
        ("fomchminfc", "historical-minutes"),
        ("fomchminec", "executive-committee-minutes"),
        ("fomcmoa", "minutes-of-actions"),
        ("fomcmod", "memorandum-of-discussion"),
        ("longerrungoals", "statement"),
    ):
        if key in name:
            return kind
    if r.get("kind") == "other" and re.fullmatch(r"fomc\d{8}greenbook\d{8}\.pdf", name):
        return "greenbook"
    return r.get("kind")


def fomc(src):
    """One record per document. Where a document exists as HTML and PDF the longer text wins."""
    groups = {}
    for r in jsonl(src / "manifest.jsonl"):
        path = src / "files" / r["file"]
        r["kind"] = _fomc_kind(r)
        if r.get("kind") in _FOMC_KINDS and path.exists() and path.suffix.lower() in (".htm", ".html", ".pdf"):
            groups.setdefault(path.stem.lower(), []).append((r, path))
    pdfs = [p for rows in groups.values() for _, p in rows if p.suffix.lower() == ".pdf"]
    pdf_text = dict(pdf_texts(pdfs, "fomc-documents"))
    for stem, rows in sorted(groups.items()):
        best = None
        for r, path in rows:
            if path.suffix.lower() == ".pdf":
                text, title = pdf_text.get(path, ""), ""
                if not looks_like_prose(text):
                    continue
            else:
                title, _, _, text = fed_page(read(path))
            # HTML keeps its paragraphs, so it wins unless the PDF holds much more (a page that only links to it).
            weight = len(text) * (1.0 if path.suffix.lower() == ".pdf" else 1.5)
            if best is None or weight > best[3]:
                best = (text, title, r, weight)
        if not best:
            continue
        text, title, r, _ = best
        if r["kind"] == "press-conference" and len(text) < 2000:
            continue  # the page that only links to the transcript
        m = re.fullmatch(r"fomchmin[a-z]{2}\d(\d{8})", stem) or re.match(r"fomc_longerrungoals_(\d{6})", stem)
        date = iso_date(m.group(1) if m and len(m.group(1)) == 8 else stem)
        if m and len(m.group(1)) == 6:
            date, title = "%s-%s" % (m.group(1)[:4], m.group(1)[4:]), "Statement on Longer-Run Goals and Monetary Policy Strategy"
        label = _FOMC_KINDS.get(r["kind"], "FOMC document")
        if not title or title.lower().startswith(("federal reserve", "monetary policy")):
            title = "%s, %s" % (label, _long_date(date)) if date else label
        yield rec("fomc-documents", stem, r["kind"], title, date, r["url"], text, author="Federal Open Market Committee")


def fed_manuals(src):
    names = {
        "bhc": "Bank Holding Company Supervision Manual",
        "cbem": "Commercial Bank Examination Manual",
        "cch": "Consumer Compliance Handbook",
        "trading": "Trading and Capital-Markets Activities Manual",
        "usbranch": "Examination Manual for U.S. Branches and Agencies of Foreign Banking Organizations",
    }
    rows = [r for r in jsonl(src / "manifest.jsonl") if r["file"].endswith(".pdf") and (src / r["file"]).exists()]
    texts = dict(pdf_texts([src / r["file"] for r in rows], "fed-supervision-manuals"))
    for r in rows:
        path = src / r["file"]
        text = texts.get(path, "")
        if not looks_like_prose(text):
            continue
        title = names.get(path.stem) or text.split("\n\n")[0][:160]
        yield rec(
            "fed-supervision-manuals",
            path.stem.lower(),
            "supervision-manual",
            title,
            iso_date(path.stem),
            r["url"],
            text,
            author="Board of Governors of the Federal Reserve System",
        )


def fed_reports(src):
    for sub, kind, label in (
        ("fsr", "financial-stability-report", "Financial Stability Report"),
        ("sr", "supervision-and-regulation-report", "Supervision and Regulation Report"),
    ):
        paths = sorted((src / sub).glob("*.pdf"))
        for path, text in pdf_texts(paths, "fed-reports"):
            if not looks_like_prose(text):
                continue
            m = re.search(r"((?:19|20)\d\d)(\d\d)(\d\d)?", path.stem)
            date = _ymd(m.group(1), m.group(2), m.group(3) or 1) if m else ""
            title = "%s, %s" % (label, _month_year(date)) if date else label
            if not re.search(r"report", path.stem, re.I):
                title = text.split("\n\n")[0][:160]
            yield rec(
                "fed-financial-stability-and-supervision-reports",
                path.stem.lower(),
                kind,
                title,
                date,
                "%s/publications/files/%s" % (FED, path.name),
                text,
                author="Board of Governors of the Federal Reserve System",
            )


# ---------------------------------------------------------------- other agencies: HTML and PDF


def treasury_press(src):
    for r in jsonl(src / "press_releases.jsonl"):
        if r.get("type") == "media-advisory" or "MEDIA ADVISORY" in (r.get("title") or "").upper():
            continue
        text = re.sub(r"\n+", "\n\n", r.get("text") or "")
        text = strip_lead(text, ("(Archived Content)", "FROM THE OFFICE OF PUBLIC AFFAIRS"))
        # Some archived 1990s releases lost the spaces between words at line ends; leave those out.
        words = text.split()
        glued = sum(1 for w in words if re.search(r"[a-z]{2}[A-Z][a-z]|[a-z]{2}\d|[a-z]{3},[a-z]{3}", w))
        if not words or glued / len(words) > 0.004:
            continue
        key = r["url"].rstrip("/").rsplit("/", 1)[-1]
        yield rec(
            "us-treasury-press-releases",
            key,
            r.get("type") or "press-release",
            r.get("title"),
            iso_date(r.get("lastmod")),
            r["url"],
            text,
            author="U.S. Department of the Treasury",
        )


_OCC_DROP = any_of(
    by(cls="breadcrumb"), by(cls="breadcrumbs"), by(cls="social-share"), by(cls="share"), by(cls="usa-breadcrumb"), by(cls="related-links")
)


def occ_bulletins(src):
    index = {r["url"].rsplit("/", 1)[-1]: r for r in jsonl(src / "index.jsonl")}
    for path in sorted((src / "bulletins").glob("*.htm*")):
        meta = index.get(path.name, {})
        html = read(path)
        text = html_to_text(html, by("main"), _OCC_DROP)
        text = re.sub(r"(?s)^.{0,600}?Share This Page:\s*", "", text)
        text = re.sub(r"\A(?:-\s*\n+)+", "", text)
        title = unescape(meta.get("title")) or first(r"<h1[^>]*>(.*?)</h1>", html)
        yield rec(
            "occ-bulletins",
            path.stem,
            "bulletin",
            title,
            iso_date(meta.get("date")),
            meta.get("url") or "",
            text,
            author="Office of the Comptroller of the Currency",
            citation=(meta.get("id") or "").replace("\xa0", " "),
        )


_NCUA_DROP = any_of(
    by(id="block-main-wasthispageuseful"),
    by(id="block-changed"),
    by(id="shareBar"),
    by(id="Breadcrumbs"),
    by(id="block-main-views-block-last-modified-block-1"),
    by(cls="publication_extras"),
)


def ncua_letters(src):
    index = {r["url"].rstrip("/").rsplit("/", 1)[-1]: r for r in jsonl(src / "index.jsonl")}
    for path in sorted((src / "letters").glob("*.htm*")):
        meta = index.get(path.stem, {})
        html = read(path)
        text = html_to_text(html, by("main"), _NCUA_DROP)
        title = unescape(meta.get("title")) or first(r"<h1[^>]*>(.*?)</h1>", html)
        m = re.search(r"/\s*([A-Z][a-z]+ (?:19|20)\d\d)\b", text[:500])
        date = iso_date(m.group(1)) if m else str(meta.get("year") or "")
        yield rec(
            "ncua-letters-to-credit-unions",
            path.stem,
            "supervisory-letter",
            title,
            date,
            meta.get("url") or "",
            text,
            author="National Credit Union Administration",
            citation=meta.get("docket") or "",
        )


def irm(src):
    for path in sorted((src / "irm").glob("*.html")):
        html = read(path)
        url = first(r"<!-- url: (\S+)", html)
        title = first(r"\| title: (.*?) \| Internal Revenue Service", html)
        text = html_to_text(html, by("article"), by(cls="col-md-4"))
        text = re.sub(r"\n*More Internal Revenue Manual\s*$", "", text)
        m = re.match(r"([\d.]+)\s+(.*)", title)
        yield rec(
            "irs-internal-revenue-manual",
            path.stem,
            "manual-section",
            title,
            iso_date(text[:400]),
            url,
            text,
            author="Internal Revenue Service",
            citation="IRM " + m.group(1) if m else "",
        )


def _pdf_docs(source, rows, doc_type, author):
    """rows: (key, path, title, date, url, citation). Yields records for PDFs with a usable text layer."""
    rows = [r for r in rows if r[1].exists()]
    texts = dict(pdf_texts([r[1] for r in rows], source))
    for key, path, title, date, url, citation in rows:
        text = texts.get(path, "")
        if looks_like_prose(text):
            yield rec(
                source,
                key,
                doc_type,
                title or text.split("\n\n")[0][:200],
                iso_date(text[:400]) or date or "",
                url,
                text,
                author=author,
                citation=citation or "",
            )


def fincen(src):
    rows = []
    for r in jsonl(src / "manifest.jsonl"):
        if r["file"].endswith(".pdf"):
            path = src / "docs" / r["file"]
            name = re.sub(r"[-_]+", " ", path.stem.split("_", 3)[-1]).strip()
            name = re.sub(r"(?i)\s*\b(508c?|final|508 final)\b\s*$", "", name)
            m = re.search(r"(20\d\d)-(\d\d)", r["url"])
            url = r["url"] if r["url"].startswith("http") else "https://www.fincen.gov" + r["url"]
            rows.append((path.stem.lower(), path, name, "%s-%s" % m.groups() if m else "", url, ""))
    yield from _pdf_docs("fincen-advisories-guidance", rows, "advisory", "Financial Crimes Enforcement Network")


def cftc_letters(src):
    rows = []
    for r in jsonl(src / "letters.jsonl"):
        number = r.get("number") or ""
        kind = r.get("letter_type") or "Staff letter"
        rows.append(
            (
                number,
                src / "pdf" / (number + ".pdf"),
                "CFTC Staff Letter %s (%s)" % (number, kind),
                iso_date(r.get("issuance_date")),
                "https://www.cftc.gov/csl/%s/download" % number,
                "CFTC Letter No. %s" % number,
            )
        )
    for r in _pdf_docs("cftc-staff-letters", rows, "staff-letter", "Commodity Futures Trading Commission"):
        r["date"] = next((d for k, _, _, d, _, _ in rows if "cftc-staff-letters:" + k == r["id"]), r["date"])
        yield r


def fcic(src):
    titles = {
        "GPO-FCIC": "The Financial Crisis Inquiry Report: Final Report of the National Commission on the Causes of the Financial and Economic Crisis in the United States",  # noqa: E501
        "fcic_final_report_conclusions": "Financial Crisis Inquiry Report: Conclusions of the Financial Crisis Inquiry Commission",
        "fcic_final_report_hennessey_holtz-eakin_thomas_dissent": "Financial Crisis Inquiry Report: Dissenting Views of Keith Hennessey, Douglas Holtz-Eakin and Bill Thomas",  # noqa: E501
        "fcic_final_report_wallison_dissent": "Financial Crisis Inquiry Report: Dissenting Statement of Peter J. Wallison",
    }
    rows = [
        (p.stem.lower(), p, titles.get(p.stem, ""), "2011-01-27", "https://www.govinfo.gov/app/details/GPO-FCIC", "")
        for p in sorted(src.glob("*.pdf"))
    ]
    yield from _pdf_docs("fcic-final-report", rows, "commission-report", "Financial Crisis Inquiry Commission")


# ---------------------------------------------------------------- GPO XML: eCFR and the Federal Register

_GPO_INLINE = {"E", "I", "B", "SU", "FR", "AC", "U", "sup", "sub", "strong", "em", "i", "b", "FTREF", "span", "a"}
_GPO_DROP = {"PRTPAGE", "BILCOD", "FRDOC", "GPH", "GID", "MATH", "STARS", "img", "EDNOTE"}
_GPO_ROW = {"ROW", "TR", "tr"}
_GPO_CELL = {"ENT", "TD", "TH", "CHED", "td", "th"}


def _flat(el):
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def gpo_text(el, skip=()):
    """Plain text of a GPO-style XML element: one paragraph per block tag, table rows as ' | ' joined cells."""
    out = []

    def walk(e):
        tag = e.tag
        if tag in _GPO_DROP or tag in skip:
            return
        if tag in _GPO_ROW:
            out.append("\n" + " | ".join(_flat(c) for c in e if c.tag in _GPO_CELL).rstrip(" |") + "\n")
            return
        if tag == "BOXHD":
            out.append("\n" + " | ".join(_flat(c) for c in e.iter("CHED")).rstrip(" |") + "\n")
            return
        if tag == "br":
            out.append("\n")
            return
        block = tag not in _GPO_INLINE
        if tag in ("SU", "sup") and (e.text or "").strip().isdigit() and len(e) == 0:
            out.append("[%s]" % e.text.strip())
            return
        if block:
            out.append("\n\n")
        out.append(re.sub(r"\s+", " ", e.text or ""))
        for c in e:
            walk(c)
            out.append(re.sub(r"\s+", " ", c.tail or ""))
        if block:
            out.append("\n\n")

    walk(el)
    return tidy("".join(out))


_SMALL = {"of", "the", "and", "for", "in", "on", "to", "a"}


def _title_case(s):
    words = s.lower().split()
    return " ".join(w if (w in _SMALL and i) else w.capitalize() for i, w in enumerate(words))


ECFR_TITLES = (12, 17, 26, 31)


def ecfr(src):
    """One record per section and per appendix of the finance titles of the Code of Federal Regulations."""
    as_of = {t["number"]: t.get("up_to_date_as_of") or "" for t in json.loads(read(src / "titles.json"))["titles"]}
    for number in ECFR_TITLES:
        path = src / "titles" / ("title-%d.xml" % number)
        if not path.exists():
            continue
        heads, stack = {}, []
        for event, el in ET.iterparse(path, events=("start", "end")):
            tag = el.tag
            if tag == "HEAD" and event == "end" and stack and heads.get(stack[-1]) is None:
                heads[stack[-1]] = _flat(el)
            if not re.fullmatch(r"DIV\d", tag):
                continue
            level = int(tag[3])
            if event == "start":
                for k in [k for k in heads if k >= level]:
                    del heads[k]
                heads[level] = None
                stack.append(level)
                continue
            stack.pop()
            head = el.find("HEAD")
            head_text = _flat(head) if head is not None else ""
            if level < 8:
                el.clear()
                continue
            # Parents end after their children, so read their HEADs from the tree built so far.
            n = el.get("N") or ""
            body = gpo_text(el, skip=("HEAD",))
            if head_text and "[Reserved]" not in head_text and len(body) >= MIN_CHARS - len(head_text):
                if level == 8:
                    cite = "%d CFR %s" % (number, n)
                    url = "https://www.ecfr.gov/current/title-%d/section-%s" % (number, n)
                    kind = "regulation-section"
                else:
                    cite = "%d CFR %s" % (number, n)
                    url = "https://www.ecfr.gov/current/title-%d" % number
                    kind = "regulation-appendix"
                yield rec(
                    "ecfr",
                    "%d-%s" % (number, re.sub(r"[^A-Za-z0-9.]+", "-", n).strip("-")),
                    kind,
                    head_text,
                    as_of.get(number, ""),
                    url,
                    head_text + "\n\n" + body,
                    author=_ecfr_agency(heads.get(3) or ""),
                    citation=cite,
                )
            el.clear()


def _ecfr_agency(chapter_head):
    """'CHAPTER II—SECURITIES AND EXCHANGE COMMISSION' -> 'Securities and Exchange Commission'."""
    name = re.split(r"[—–-]", chapter_head, maxsplit=1)[-1].strip() if re.search(r"[—–-]", chapter_head) else ""
    return _title_case(re.sub(r"\s*\(CONTINUED\)", "", name, flags=re.I))


FR_AGENCIES = {
    "securities-and-exchange-commission",
    "federal-reserve-system",
    "federal-deposit-insurance-corporation",
    "commodity-futures-trading-commission",
    "consumer-financial-protection-bureau",
    "national-credit-union-administration",
    "federal-housing-finance-agency",
    "federal-housing-finance-board",
    "federal-housing-enterprise-oversight-office",
    "farm-credit-administration",
    "farm-credit-system-insurance-corporation",
    "financial-stability-oversight-council",
    "federal-financial-institutions-examination-council",
    "pension-benefit-guaranty-corporation",
    "internal-revenue-service",
    "comptroller-of-the-currency",
    "thrift-supervision-office",
    "financial-crimes-enforcement-network",
    "foreign-assets-control-office",
    "fiscal-service",
    "public-debt-bureau",
    "financial-research-office",
    "community-development-financial-institutions-fund",
    "investment-security-office",
    "monetary-offices",
}
# Treasury itself counts; its non-financial bureaus (alcohol and tobacco tax, customs, the Mint and so on) do not.
FR_TREASURY = "treasury-department"
FR_TYPES = {"RULE": "rule", "PRORULE": "proposed-rule", "NOTICE": "notice"}


def _fr_wanted(agencies):
    slugs = {a.get("slug") for a in agencies if a.get("slug")}
    if slugs & FR_AGENCIES:
        return True
    return slugs == {FR_TREASURY}


def federal_register(src, kinds=("rule", "proposed-rule")):
    """One record per Federal Register document published by a financial regulator or the Treasury."""
    for path in sorted((src / "issues").glob("FR-*.xml")):
        day = path.stem[3:]
        meta = {m["document_number"]: m for m in jsonl(src / "meta" / (day + ".jsonl")) if m.get("document_number")}
        if not meta:
            continue
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        vol = (root.findtext("VOL") or "").strip()
        for el in root.iter():
            kind = FR_TYPES.get(el.tag)
            if kind not in kinds:
                continue
            frdoc = _flat(el.find(".//FRDOC")) if el.find(".//FRDOC") is not None else ""
            m = re.search(r"FR Doc\.?\s*([A-Za-z]?\d+[–—-]\d+)", frdoc)
            if not m:
                continue
            number = re.sub(r"[–—]", "-", m.group(1))
            info = meta.get(number)
            if not info or not _fr_wanted(info.get("agencies") or []):
                continue
            text = gpo_text(el)
            names = [a.get("name") or a.get("raw_name") or "" for a in info.get("agencies") or []]
            page = info.get("start_page")
            yield rec(
                "federal-register",
                number,
                kind,
                info.get("title") or _flat(el.find(".//SUBJECT")) if el.find(".//SUBJECT") is not None else info.get("title"),
                day,
                info.get("html_url") or "",
                text,
                author="; ".join(n for n in names if n),
                citation="%s FR %s" % (vol, page) if vol and page else "",
            )


# ---------------------------------------------------------------- United States Code (USLM XML)

USC_TITLES = ("11", "12", "15", "26", "31")
_USLM = "{http://xml.house.gov/schemas/uslm/1.0}"
_USC_INLINE = {"ref", "date", "inline", "i", "b", "sup", "sub", "span", "quotedContent", "term", "shortTitle"}
_USC_SKIP = {"notes", "sourceCredit", "toc", "note"}


def usc_text(el):
    out = []

    def walk(e):
        tag = e.tag.replace(_USLM, "")
        if tag in _USC_SKIP:
            return
        if tag in ("tr",):
            out.append("\n" + " | ".join(_flat(c) for c in e).rstrip(" |") + "\n")
            return
        block = tag not in _USC_INLINE and tag not in ("num", "heading")
        if block:
            out.append("\n")
        out.append(re.sub(r"\s+", " ", e.text or ""))
        for c in e:
            walk(c)
            out.append(re.sub(r"\s+", " ", c.tail or ""))
        if tag == "num":
            out.append(" ")
        elif tag == "heading" or block:
            out.append("\n")

    walk(el)
    text = tidy(re.sub(r"\n\s*\n+", "\n", "".join(out)))
    # A subdivision's number sits on its own line after the walk; pull the text up beside it.
    for _ in range(4):
        text = re.sub(r"(?m)^((?:\([A-Za-z0-9]+\))+)\n(?=\S)", r"\1 ", text)
    return text


def us_code(src):
    """One record per section of the finance titles of the United States Code."""
    for number in USC_TITLES:
        zips = sorted(src.glob("xml_usc%s@*.zip" % number))
        if not zips:
            continue
        with zipfile.ZipFile(zips[-1]) as z:
            root = ET.fromstring(z.read(z.namelist()[0]))
        created = iso_date(root.findtext("%smeta/{http://purl.org/dc/terms/}created" % _USLM))
        title_head = _flat(root.find(".//%stitle/%sheading" % (_USLM, _USLM)))
        for sec in root.iter(_USLM + "section"):
            ident = sec.get("identifier") or ""
            m = re.fullmatch(r"/us/usc/t(\w+)/s([\w.\-–]+)", ident)
            if not m:
                continue
            num = _flat(sec.find(_USLM + "num")) if sec.find(_USLM + "num") is not None else ""
            head = _flat(sec.find(_USLM + "heading")) if sec.find(_USLM + "heading") is not None else ""
            text = usc_text(sec)
            credit = sec.find(_USLM + "sourceCredit")
            if credit is not None and len(text) > MIN_CHARS:
                text += "\n\n" + _flat(credit)
            if re.match(r"(Repealed|Omitted|Transferred|Renumbered)\b", head):
                continue
            plain = re.sub(r"[–—]", "-", m.group(2))
            yield rec(
                "us-code",
                "%s-%s" % (m.group(1), plain),
                "statute-section",
                ("%s %s" % (num, head)).strip(),
                created,
                "https://uscode.house.gov/view.xhtml?req=granuleid:USC-prelim-title%s-section%s&num=0&edition=prelim" % (m.group(1), plain),
                text,
                author="Title %s, %s" % (number, _title_case(title_head)),
                citation="%s U.S.C. § %s" % (m.group(1), m.group(2)),
            )


SOURCES = {
    "fomc-documents": fomc,
    "fed-speeches-testimony": fed_speeches,
    "fed-beige-book": fed_beige_book,
    "fed-board-press-releases": fed_press_releases,
    "fed-feds-notes-html": fed_feds_notes,
    "fed-sr-letters": fed_sr_letters,
    "fed-supervision-manuals": fed_manuals,
    "fed-financial-stability-and-supervision-reports": fed_reports,
    "us-treasury-press-releases": treasury_press,
    "occ-bulletins": occ_bulletins,
    "ncua-letters-to-credit-unions": ncua_letters,
    "fincen-advisories-guidance": fincen,
    "cftc-staff-letters": cftc_letters,
    "irs-internal-revenue-manual": irm,
    "fcic-final-report": fcic,
    "ecfr": ecfr,
    "us-code": us_code,
    "federal-register": federal_register,
    "federal-register-notices": lambda src: federal_register(src, kinds=("notice",)),
}
# A config that reads another source's download.
DATA_DIR = {"federal-register-notices": "federal-register"}


# ---------------------------------------------------------------- writer


class Writer:
    def __init__(self, source):
        self.dir = OUT / "data" / source
        self.dir.mkdir(parents=True, exist_ok=True)
        for old in self.dir.glob("part-*.jsonl.gz"):
            old.unlink()
        self.part, self.chars, self.fh = 0, 0, None
        self.seen_id, self.seen_text = set(), set()
        self.stats = {"documents": 0, "chars": 0, "dropped_short": 0, "dropped_duplicate": 0, "dates": [], "doc_types": {}}

    def add(self, r):
        text = r["text"] = mask_emails(tidy(r["text"]))
        if len(text) < MIN_CHARS:
            self.stats["dropped_short"] += 1
            return
        digest = hashlib.sha1(text.encode("utf-8")).digest()
        if r["id"] in self.seen_id or digest in self.seen_text:
            self.stats["dropped_duplicate"] += 1
            return
        self.seen_id.add(r["id"])
        self.seen_text.add(digest)
        if self.fh is None or self.chars > SHARD_CHARS:
            if self.fh:
                self.fh.close()
            name = self.dir / ("part-%05d.jsonl.gz" % self.part)
            self.fh = gzip.open(name, "wt", encoding="utf-8", compresslevel=6)  # noqa: SIM115 (closed in close())
            self.part += 1
            self.chars = 0
        self.fh.write(json.dumps({k: r[k] for k in FIELDS}, ensure_ascii=False) + "\n")
        self.chars += len(text)
        s = self.stats
        s["documents"] += 1
        s["chars"] += len(text)
        s["doc_types"][r["doc_type"]] = s["doc_types"].get(r["doc_type"], 0) + 1
        if r["date"]:
            s["dates"].append(r["date"])

    def close(self):
        if self.fh:
            self.fh.close()
        s = self.stats
        dates = sorted(s.pop("dates"))
        s["first_date"], s["last_date"] = (dates[0], dates[-1]) if dates else ("", "")
        s["undated"] = s["documents"] - len(dates)
        s["files"] = self.part
        s["bytes"] = sum(p.stat().st_size for p in self.dir.glob("part-*.jsonl.gz"))
        return s


def build(names):
    stats_path = OUT / "stats.json"
    stats = json.loads(stats_path.read_text()) if stats_path.exists() else {}
    for name in names:
        src = DATA / DATA_DIR.get(name, name)
        if not src.exists():
            print("%-48s no data, skipped" % name)
            continue
        w = Writer(name)
        for r in SOURCES[name](src):
            w.add(r)
        stats[name] = s = w.close()
        print(
            "%-48s %7d docs %8.1fM chars %7.1f MB gz  %s..%s  short %d dup %d undated %d"
            % (
                name,
                s["documents"],
                s["chars"] / 1e6,
                s["bytes"] / 1e6,
                s["first_date"],
                s["last_date"],
                s["dropped_short"],
                s["dropped_duplicate"],
                s["undated"],
            )
        )
        stats_path.write_text(json.dumps(stats, indent=1, sort_keys=True))


ABOUT = {
    "fomc-documents": "FOMC minutes since 1936, statements, meeting and press conference transcripts, Tealbooks, Greenbooks and Bluebooks",
    "fed-speeches-testimony": "Speeches and congressional testimony by Federal Reserve Board members",
    "fed-beige-book": "The Beige Book: economic conditions in the twelve Federal Reserve districts, eight times a year",
    "fed-board-press-releases": "Federal Reserve Board press releases",
    "fed-feds-notes-html": "FEDS Notes: short research articles by Federal Reserve Board economists",
    "fed-sr-letters": "Supervision and Regulation (SR) letters: Federal Reserve guidance to banks and examiners",
    "fed-supervision-manuals": "Federal Reserve examination manuals for banks, holding companies and trading activities",
    "fed-financial-stability-and-supervision-reports": "The Federal Reserve's Financial Stability Reports and Supervision and Regulation Reports",  # noqa: E501
    "us-treasury-press-releases": "US Treasury press releases, statements and remarks",
    "occ-bulletins": "OCC bulletins: guidance to national banks and federal savings associations",
    "ncua-letters-to-credit-unions": "NCUA letters to credit unions and supervisory guidance",
    "fincen-advisories-guidance": "FinCEN advisories, alerts and notices on money laundering and illicit finance",
    "cftc-staff-letters": "CFTC staff letters: no-action, interpretive and exemptive letters on derivatives rules",
    "irs-internal-revenue-manual": "The Internal Revenue Manual: the IRS's own procedures, section by section",
    "fcic-final-report": "The Financial Crisis Inquiry Commission's final report and dissents",
    "ecfr": "Code of Federal Regulations, Titles 12 (banks), 17 (securities and commodities), 26 (tax) and 31 (money and finance), one record per section",  # noqa: E501
    "us-code": "United States Code, Titles 11 (bankruptcy), 12 (banks), 15 (commerce and securities), 26 (tax) and 31 (money and finance), one record per section",  # noqa: E501
    "federal-register": "Final and proposed rules from the SEC, Federal Reserve, Treasury, IRS, OCC, FDIC, CFTC, CFPB, NCUA, FHFA and other financial regulators, with their preambles",  # noqa: E501
    "federal-register-notices": "Federal Register notices from the same financial regulators (mostly SEC notices of exchange rule filings)",
}


def show(name, n=3, width=700):
    rows = []
    for part in sorted((OUT / "data" / name).glob("part-*.jsonl.gz")):
        with gzip.open(part, "rt", encoding="utf-8") as fh:
            rows.extend(json.loads(line) for line in fh)
    random.seed(7)
    for r in random.sample(rows, min(n, len(rows))):
        print("=" * 100)
        print({k: r[k] for k in FIELDS if k != "text"})
        print("chars:", len(r["text"]))
        print(r["text"][:width])
        print("  [...]")
        print(r["text"][-250:])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("sources", nargs="*")
    ap.add_argument("--show", action="store_true", help="print a few built records instead of building")
    ap.add_argument("-n", type=int, default=3)
    args = ap.parse_args()
    unknown = [s for s in args.sources if s not in SOURCES]
    if unknown:
        sys.exit("unknown source: %s" % ", ".join(unknown))
    if args.show:
        for s in args.sources:
            show(s, args.n)
    else:
        build(args.sources or list(SOURCES))

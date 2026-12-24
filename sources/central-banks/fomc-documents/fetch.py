"""Fetch fomc-documents: FOMC statements, minutes, press conference transcripts, projections, and the historical archive.

Crawl plan (all under https://www.federalreserve.gov/monetarypolicy/):
  1. fomccalendars.htm lists every meeting of 2021 onwards with links to its documents.
  2. fomchistorical<YYYY>.htm (1936-2020) lists the historical record per year: minutes, transcripts,
     Bluebooks/Greenbooks/Tealbooks, memoranda of discussion, agendas, Beige Books, conference calls.
  3. Every linked document (/monetarypolicy/files/*.pdf|htm|zip, fomcminutes*.htm, fomcpresconf*.htm,
     fomcprojtabl*.htm, /newsevents/pressreleases/monetary*.htm) is saved under files/ and indexed in manifest.jsonl.
     Minutes of 1993-2007 sit at /fomc/minutes/<date>.htm and are saved as fomcminutes<date>.htm.
  4. A press conference page (fomcpresconf*.htm) only links to its transcript, so the linked
     /mediacenter/files/FOMCpresconf<date>.pdf is fetched as well.

fetch(out_dir, limit=None)
  limit=N    -> newest N documents (page order: 2021+ calendar first, then 2020 backwards)
  limit=None -> everything (about 5,700 PDFs, ~6 GB, plus HTML); resumable, existing files are skipped
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
YEARS = list(range(2020, 1935, -1))
DOC_RE = re.compile(
    r'href="(/monetarypolicy/files/[^"#?]+|/monetarypolicy/fomc(?:minutes|presconf|projtabl|moa)[0-9]{8}\.htm'
    r"|/newsevents/pressreleases/monetary[0-9]{8}[a-z][0-9]?\.htm"
    r'|/fomc/minutes/(?:[0-9]{4}/)?[0-9]{8}(?:min)?\.htm)"',
    re.I,
)
OLD_MINUTES_RE = re.compile(r"/fomc/minutes/(?:[0-9]{4}/)?([0-9]{8})(?:min)?\.htm", re.I)
TRANSCRIPT_RE = re.compile(r'href="(/mediacenter/files/FOMCpresconf[0-9]{8}\.pdf)"', re.I)


def _name(href):
    m = OLD_MINUTES_RE.fullmatch(href)
    return "fomcminutes%s.htm" % m.group(1) if m else href.rsplit("/", 1)[-1]


def _kind(name):
    n = name.lower()
    for key, kind in (
        ("minutes", "minutes"),
        ("presconf", "press-conference"),
        ("projtabl", "projections"),
        ("monetary", "statement"),
        ("bluebook", "bluebook"),
        ("gbpt", "greenbook"),
        ("gbsup", "greenbook-supplement"),
        ("tealbook", "tealbook"),
        ("beige", "beige-book"),
        ("agenda", "agenda"),
        ("confcall", "conference-call"),
        ("meeting", "transcript"),
        ("material", "meeting-material"),
        ("moa", "memorandum-of-discussion"),
        ("sep", "projections"),
        ("redbook", "redbook"),
        ("ropa", "record-of-policy-actions"),
    ):
        if key in n:
            return kind
    return "other"


def _pages():
    yield "/monetarypolicy/fomccalendars.htm", "2021+"
    for y in YEARS:
        yield "/monetarypolicy/fomchistorical%d.htm" % y, str(y)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    manifest = out_dir / "manifest.jsonl"
    seen, n_docs, files = set(), 0, []
    with open(manifest, "w", encoding="utf-8") as mf:
        for page, label in _pages():
            try:
                html = http.get_text(BASE + page)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            queue = DOC_RE.findall(html)
            for href in queue:
                if href in seen:
                    continue
                seen.add(href)
                name = _name(href)
                dest = out_dir / "files" / name
                if not dest.exists():
                    http.download(BASE + href, dest)
                if "presconf" in name.lower() and name.lower().endswith(".htm"):
                    queue.extend(TRANSCRIPT_RE.findall(dest.read_text(encoding="utf-8", errors="replace")))
                n_docs += 1
                files.append(str(dest))
                mf.write(
                    json.dumps(
                        {
                            "url": BASE + href,
                            "file": name,
                            "kind": _kind(name),
                            "listed_on": page,
                            "period": label,
                            "bytes": dest.stat().st_size,
                        }
                    )
                    + "\n"
                )
                if limit is not None and n_docs >= limit:
                    return {"files": [str(manifest)] + files, "records": n_docs, "notes": "sample: newest documents"}
    return {"files": [str(manifest)], "records": n_docs, "notes": "all documents; files in files/"}

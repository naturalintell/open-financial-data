"""Fetch scotus-oral-argument-transcripts: official US Supreme Court oral-argument transcripts, 1968-present.

The Court publishes one PDF per argued case on supremecourt.gov (same-day since 2006; pre-2000 transcripts are
library scans carrying an OCR text layer). Yearly index pages are static HTML:
  https://www.supremecourt.gov/oral_arguments/argument_transcript/<year>     (2000 onwards, and the current term)
  https://www.supremecourt.gov/oral_arguments/archived_transcripts/<year>    (1968-1999)
The expected pattern is tried first; the other only if the first lists no transcripts (keeps to the 1 s crawl-delay).

Per run the fetcher writes:
  index.jsonl        one line per transcript: year, docket, case name, pdf url
  txt/<year>/<file>.txt   text layer via `pdftotext` (poppler, GPL binary, used only as an external tool); the PDF is
                     deleted after extraction. If pdftotext is missing the PDFs are kept in pdf/<year>/.

fetch(out_dir, limit=None)
  limit=N    -> N transcripts spread evenly over 1968-present (so the sample spans scan and born-digital eras)
  limit=None -> every transcript (about 6,600), resumable: existing files are skipped
"""

import json
import re
import shutil
import subprocess
import time
import datetime as dt
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

BASE = "https://www.supremecourt.gov/oral_arguments/"
START = 1968
HREF = re.compile(r"href=['\"]([^'\"]*\.pdf)['\"][^>]*>([^<]*)</a>")
TITLE = re.compile(r"\s*</(?:div|span)>\s*<(?:div|span)[^>]*>([^<]+)<")


def _pace():
    time.sleep(0.8)  # robots.txt declares Crawl-delay: 1 for supremecourt.gov (http helper adds 0.2 s)


def _index():
    rows, seen = [], set()
    for year in range(START, dt.date.today().year + 1):
        order = ("archived_transcripts", "argument_transcript") if year < 2000 else ("argument_transcript", "archived_transcripts")
        found = False
        for page in order:
            if found:
                break
            url = "%s%s/%d" % (BASE, page, year)
            _pace()
            try:
                html = http.get_text(url, retries=1)
            except http.FetchError:
                continue
            for m in HREF.finditer(html):
                pdf = urljoin(url, m.group(1))
                if "transcript" not in pdf or pdf in seen:
                    continue
                seen.add(pdf)
                found = True
                tail = html[m.end() : m.end() + 600]
                t = TITLE.match(tail)
                rows.append(
                    {
                        "year": year,
                        "docket": m.group(2).strip(),
                        "case": (t.group(1).strip() if t else "").replace("&amp;", "&"),
                        "pdf": pdf,
                    }
                )
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = _index()
    (out_dir / "index.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    pick = rows
    if limit is not None and limit < len(rows):
        step = len(rows) / float(limit)
        pick = [rows[int(i * step)] for i in range(limit)]
    have_pdftotext = shutil.which("pdftotext") is not None
    files, n = [str(out_dir / "index.jsonl")], 0
    for r in pick:
        name = r["pdf"].rsplit("/", 1)[-1]
        pdf = out_dir / "pdf" / str(r["year"]) / name
        txt = out_dir / "txt" / str(r["year"]) / (name + ".txt")
        n += 1
        if have_pdftotext and txt.exists():
            files.append(str(txt))
            continue
        if not pdf.exists():
            _pace()
            http.download(r["pdf"], pdf)
        if have_pdftotext:
            txt.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["pdftotext", "-layout", str(pdf), str(txt)], check=False, timeout=120)
            if txt.exists() and txt.stat().st_size > 0:
                pdf.unlink()  # scans are up to 10 MB each; the text layer is all the corpus needs
                files.append(str(txt))
                continue
        files.append(str(pdf))
    return {
        "files": files[:60],
        "records": n,
        "notes": "%d transcripts indexed, %d fetched; pdftotext %s"
        % (len(rows), n, "used" if have_pdftotext else "not installed (PDFs only)"),
    }

"""Fetch cullen-commission-money-laundering-inquiry: hearing transcripts and exhibits of the Cullen Commission of Inquiry
into Money Laundering in British Columbia (Canada, 2019-2022).

Static file tree, no key:
  https://cullencommission.ca/transcripts/          145 daily transcript PDFs under /data/transcripts/
  https://cullencommission.ca/exhibits/?page=all    about 1,040 exhibit PDFs on the BC government object store
Each PDF is saved as-is; when the poppler `pdftotext` binary is on PATH the text layer is also written next to it
(scanned exhibits yield no text and need OCR, see source.json construction).

fetch(out_dir, limit=None)
  limit=N    -> N transcripts and N exhibits, spread evenly over each list
  limit=None -> every transcript and exhibit (resumable: existing files are skipped); writes index.json
"""

import json
import re
import shutil
import subprocess
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://cullencommission.ca"
PDF = re.compile(r'href="([^"]+\.pdf)"', re.I)


def _urls(page):
    html = http.get_text(BASE + page)
    out = []
    for h in PDF.findall(html):
        if "Disclaimer" in h:
            continue
        u = urllib.parse.urljoin(BASE + "/", h)
        if u not in out:
            out.append(u)
    return out


def _spread(items, n):
    if n is None or n >= len(items):
        return items
    step = len(items) / float(n)
    return [items[int(i * step)] for i in range(n)]


def _save(url, folder):
    name = re.sub(r'[\\/:*?"<>|]', "_", urllib.parse.unquote(url.rsplit("/", 1)[1]))
    dest = folder / name
    if not dest.exists():
        http.download(urllib.parse.quote(url, safe=":/%"), dest)
    files = [str(dest)]
    if shutil.which("pdftotext"):
        txt = dest.with_suffix(".txt")
        if not txt.exists():
            subprocess.run(["pdftotext", "-layout", str(dest), str(txt)], check=False, timeout=300)
        if txt.exists():
            files.append(str(txt))
    return files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    tr_dir, ex_dir = out_dir / "transcripts", out_dir / "exhibits"
    tr_dir.mkdir(parents=True, exist_ok=True)
    ex_dir.mkdir(parents=True, exist_ok=True)
    transcripts = _urls("/transcripts/")
    exhibits = _urls("/exhibits/?page=all")
    (out_dir / "index.json").write_text(json.dumps({"transcripts": transcripts, "exhibits": exhibits}, indent=1), encoding="utf-8")
    files = [str(out_dir / "index.json")]
    n = 0
    for url in _spread(transcripts, limit):
        files += _save(url, tr_dir)
        n += 1
    for url in _spread(exhibits, limit):
        files += _save(url, ex_dir)
        n += 1
    return {
        "files": files,
        "records": n,
        "notes": "%d transcripts and %d exhibits listed; fetched %d PDFs" % (len(transcripts), len(exhibits), n),
    }

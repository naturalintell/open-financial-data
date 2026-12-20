"""Fetch au-banking-royal-commission-transcripts-and-submissions: the Royal Commission into Misconduct in the Banking,
Superannuation and Financial Services Industry (Hayne, Australia, 2018-2019): hearing transcripts, written and closing
submissions of the parties, background papers, interim and final reports.

The commission site (financialservices.royalcommission.gov.au) was taken offline; the Internet Archive Wayback Machine
holds a full capture. The file list comes from the Wayback CDX API (no key), each PDF from
https://web.archive.org/web/<timestamp>id_/<original url> (raw bytes). Public submissions by individuals under
/Submissions/ are deliberately NOT collected (private persons' stories). When poppler `pdftotext` is on PATH the text
layer is written next to each PDF.

fetch(out_dir, limit=None)
  limit=N    -> N PDFs spread evenly over the sorted list (transcripts, submissions, reports, background papers)
  limit=None -> every PDF (about 250), resumable (existing files skipped); writes index.json with CDX metadata
"""

import json
import re
import shutil
import subprocess
import urllib.parse
from pathlib import Path

from ofd import http

CDX = "https://web.archive.org/cdx/search/cdx"
HOST = "financialservices.royalcommission.gov.au"
KEEP = re.compile(
    r"/(public-hearings/Documents/(transcripts-2018|Round-[0-9]-(written|closing)-submissions)/|"
    r"Documents/(fsrc[^/]*\.pdf|Signed-Letters[^/]*\.pdf|interim-report/)|publications/Documents/)",
    re.I,
)


def _listing():
    # No collapse: many URLs have a truncated early capture (cut at about 1 MB by the crawler) and a complete later one,
    # so keep the largest 200 capture per URL.
    rows = http.get_json(
        CDX,
        params={
            "url": HOST + "/*",
            "filter": ["mimetype:application/pdf", "statuscode:200"],
            "output": "json",
            "fl": "original,timestamp,length",
        },
    )[1:]
    best = {}
    for original, ts, length in rows:
        base = original.split("?")[0]
        if not KEEP.search(base):
            continue
        key = base.lower()
        if key not in best or int(length) > best[key]["bytes"]:
            best[key] = {"url": base, "timestamp": ts, "bytes": int(length)}
    return sorted(best.values(), key=lambda r: r["url"].lower())


def _spread(items, n):
    if n is None or n >= len(items):
        return items
    step = len(items) / float(n)
    return [items[int(i * step)] for i in range(n)]


def _save(row, folder):
    rel = urllib.parse.unquote(row["url"].split(HOST + "/", 1)[1])
    dest = folder / re.sub(r'[\\:*?"<>|]', "_", rel)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        for stamp in (row["timestamp"], "2"):
            try:
                http.download("https://web.archive.org/web/%sid_/%s" % (stamp, urllib.parse.quote(row["url"], safe=":/%")), dest)
                break
            except http.FetchError as e:
                if e.status not in (404, 403):
                    raise
        else:
            return []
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
    pdf_dir = out_dir / "pdf"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    rows = _listing()
    (out_dir / "index.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    files, n = [str(out_dir / "index.json")], 0
    for row in _spread(rows, limit):
        got = _save(row, pdf_dir)
        if got:
            n += 1
            files += got
    return {
        "files": files,
        "records": n,
        "notes": "%d PDFs listed by CDX (%.0f MB archived); fetched %d" % (len(rows), sum(r["bytes"] for r in rows) / 1e6, n),
    }

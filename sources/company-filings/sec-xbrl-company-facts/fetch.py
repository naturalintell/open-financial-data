"""Fetch sec-xbrl-company-facts: every XBRL fact ever reported by every filer, one JSON per CIK.

Bulk file: companyfacts.zip (CIK##########.json members). API equivalents on data.sec.gov:
  /api/xbrl/companyfacts/CIK##########.json
  /api/xbrl/companyconcept/CIK##########/{taxonomy}/{tag}.json
  /api/xbrl/frames/{taxonomy}/{tag}/{unit}/{period}.json   (one fact per company for a period, cross-section)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N members from the remote zip via HTTP Range, plus one frames API call
  limit=None -> companyfacts.zip whole, kept zipped (resumable)
"""

from pathlib import Path

from ofd import http

URL = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
FRAME = "https://data.sec.gov/api/xbrl/frames/us-gaap/Assets/USD/CY2023Q4I.json"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "companyfacts.zip"
        http.download(URL, dest)
        return {"files": [str(dest)], "records": 0, "notes": "whole zip; frames API is derivable from it"}
    z = http.open_remote_zip(URL)
    names = [n for n in z.namelist() if n.endswith(".json")]
    step = max(1, len(names) // limit)
    files = []
    for name in names[::step][:limit]:
        dest = out_dir / name
        with z.open(name) as src:
            dest.write_bytes(src.read(2_000_000))  # a big filer's file is 10+ MB; cut for the sample
        files.append(str(dest))
    fr = out_dir / "frame-us-gaap-Assets-USD-CY2023Q4I.json"
    http.download(FRAME, fr)
    files.append(str(fr))
    return {"files": files[:20], "records": len(files), "notes": "%d members in zip; members cut at 2 MB in sample" % len(names)}

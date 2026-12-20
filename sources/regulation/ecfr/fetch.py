"""Fetch ecfr: the current Code of Federal Regulations, one full XML file per title, plus amendment history.

Per title (financial titles first):
  - titles/title-N.xml          full current text of the title (eCFR versioner API, as of up_to_date_as_of)
  - versions/title-N.json       every section version with its amendment/issue dates (small JSON)
Plus once: titles.json (index) and agencies.json (agency -> CFR chapter map).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N titles in priority order (17 SEC, 12 Banking, 31, 26, 13, 15, 16...)
  limit=None -> all 50 titles (resumable: existing files are skipped)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://www.ecfr.gov/api"
# Finance-relevant titles first so a small sample is already meaningful.
PRIORITY = [17, 12, 31, 26, 13, 15, 16, 11, 24, 29, 45, 49, 40]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "titles").mkdir(parents=True, exist_ok=True)
    (out_dir / "versions").mkdir(parents=True, exist_ok=True)
    index = http.get_json(BASE + "/versioner/v1/titles.json")
    (out_dir / "titles.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    agencies = http.get_json(BASE + "/admin/v1/agencies.json")
    (out_dir / "agencies.json").write_text(json.dumps(agencies, ensure_ascii=False), encoding="utf-8")
    titles = [t for t in index["titles"] if not t.get("reserved")]
    rank = {n: i for i, n in enumerate(PRIORITY)}
    titles.sort(key=lambda t: (rank.get(t["number"], 99), t["number"]))
    if limit is not None:
        titles = titles[:limit]
    files, nbytes = [], 0
    for t in titles:
        n = t["number"]
        date = t["up_to_date_as_of"]
        xml = out_dir / "titles" / ("title-%d.xml" % n)
        ver = out_dir / "versions" / ("title-%d.json" % n)
        if not xml.exists():
            # the API refuses uncompressed requests (HTTP 406), so use http.get, which negotiates gzip
            # (http.download forces identity encoding: shared-library gap, worked around here).
            body = http.get(BASE + "/versioner/v1/full/%s/title-%d.xml" % (date, n), timeout=300).content
            tmp = xml.with_name(xml.name + ".part")
            tmp.write_bytes(body)
            tmp.replace(xml)
        if not ver.exists():
            data = http.get_json(BASE + "/versioner/v1/versions/title-%d.json" % n)
            ver.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        files += [str(xml), str(ver)]
        nbytes += xml.stat().st_size
    return {
        "files": files[:20],
        "records": len(titles),
        "notes": "%d titles, %.1f MB of XML; agencies.json lists %d agencies"
        % (len(titles), nbytes / 1e6, len(agencies.get("agencies", []))),
    }

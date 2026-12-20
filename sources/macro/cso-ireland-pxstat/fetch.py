"""Fetch cso-ireland-pxstat: Ireland's Central Statistics Office PxStat open data (data.cso.ie), keyless REST API.

PxStat.Data.Cube_API.ReadCollection lists every published table ("matrix", ~13,300: CPI, national accounts, labour force, trade,
housing and residential property prices, population, census small areas, vital statistics). ReadDataset/{matrix}/CSV/1.0/en returns each table as CSV.
Saved files:
  catalogue.jsonl              one line per matrix: code, label, last update, dimension ids
  data/{matrix}.csv            the table as served (long format: statistic, period, classifications, VALUE)
  data/_failed.txt             matrices that errored

fetch(out_dir, limit=None)
  limit=N    -> sample: only tables updated in the last 10 days (ReadCollection/<date>), N of them, first 300 KB of each CSV
  limit=None -> the whole collection and every table in full; resumable by file
"""

import datetime as dt
import json
import socket
import time
from pathlib import Path

from ofd import http

_ga = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [r for r in _ga(*a, **k) if r[0] == socket.AF_INET] or _ga(*a, **k)

API = "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API"
SAMPLE_BYTES = 300_000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    url = API + ".ReadCollection"
    if limit is not None:
        url += "/" + (dt.date.today() - dt.timedelta(days=10)).isoformat()
    col = http.get_json(url, timeout=600)
    items = col.get("link", {}).get("item", [])
    if not items:
        raise RuntimeError("empty collection (API changed?)")
    cat = []
    for it in items:
        ext = it.get("extension", {})
        cat.append(
            {"matrix": ext.get("matrix"), "label": it.get("label"), "updated": it.get("updated"), "dimensions": list(it.get("id", []))}
        )
    (out_dir / "catalogue.jsonl").write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cat) + "\n", encoding="utf-8")
    codes = [c["matrix"] for c in cat if c["matrix"]]
    if limit is not None:
        codes = codes[:limit]
    files, failed, rows = [str(out_dir / "catalogue.jsonl")], [], 0
    for m in codes:
        dest = out_dir / "data" / (m + ".csv")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        try:
            if limit is not None:
                r = http.get("%s.ReadDataset/%s/CSV/1.0/en" % (API, m), max_bytes=SAMPLE_BYTES, timeout=300)
                dest.write_bytes(r.content)
            else:
                http.download("%s.ReadDataset/%s/CSV/1.0/en" % (API, m), dest, timeout=600, resume=False)
        except http.FetchError as e:
            failed.append("%s\t%s" % (m, str(e)[:160].replace("\n", " ")))
            continue
        files.append(str(dest))
        rows += max(0, dest.read_bytes().count(b"\n") - 1)
        time.sleep(0.1)
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {
        "files": files,
        "records": rows,
        "notes": "%d of %d matrices ok, %d CSV rows (sample rows are truncated at %d bytes per table)"
        % (len(codes) - len(failed), len(codes), rows, SAMPLE_BYTES),
    }

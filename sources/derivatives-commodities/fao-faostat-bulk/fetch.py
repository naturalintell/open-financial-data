"""Fetch fao-faostat-bulk: FAOSTAT bulk downloads (global food and agriculture statistics).

FAOSTAT's bulk site lists 69 domains (crop and livestock production, trade matrix, producer prices,
food balance sheets, supply-utilization accounts, consumer prices, fertilizers, land use, emissions,
forestry, investment, macro indicators, ...) as normalised CSV zips:
  https://bulks-faostat.fao.org/production/datasets_E.json     (catalogue with FileLocation, FileSize, FileRows)
  https://bulks-faostat.fao.org/production/{Name}_E_All_Data_(Normalized).zip
Each zip holds the main CSV plus code lists (areas, items, elements, flags).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N data rows of each of six commodity-relevant domains (QCL crop and
                livestock production, PP producer prices, TM detailed trade matrix, FBS food balance
                sheets, CP consumer prices, RFB fertilizers by product), streamed from the remote zip
  limit=None -> all 69 domain zips saved as-is (about 1.5 GB zipped, 26 GB as CSV; resumable by size)
"""

import io
import json
import urllib.parse
from pathlib import Path

from ofd import http

CATALOGUE = "https://bulks-faostat.fao.org/production/datasets_E.json"
SAMPLE_CODES = ["QCL", "PP", "TM", "FBS", "CP", "RFB"]


def catalogue():
    data = json.loads(http.get_text(CATALOGUE))
    return data["Datasets"]["Dataset"]


def _url(entry):
    loc = entry["FileLocation"]
    head, name = loc.rsplit("/", 1)
    return head + "/" + urllib.parse.quote(name)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ds = catalogue()
    (out_dir / "datasets_E.json").write_text(json.dumps(ds, indent=1, ensure_ascii=False), encoding="utf-8")
    files, n = [str(out_dir / "datasets_E.json")], 0
    if limit is None:
        for e in ds:
            dest = out_dir / (e["DatasetCode"] + "_" + Path(e["FileLocation"]).name)
            if not dest.exists():
                http.download(_url(e), dest)
            files.append(str(dest))
            n += 1
        return {"files": files[:40], "records": n, "notes": "%d domain zips" % n}
    by_code = {e["DatasetCode"]: e for e in ds}
    for code in SAMPLE_CODES:
        e = by_code.get(code)
        if not e:
            continue
        z = http.open_remote_zip(_url(e))
        member = next(m for m in z.namelist() if m.endswith("All_Data_(Normalized).csv"))
        dest = out_dir / (code + ".head.csv")
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                n += 1
        files.append(str(dest))
    return {
        "files": files,
        "records": n,
        "notes": "first %d rows of %d domains; catalogue lists %d domains" % (limit, len(SAMPLE_CODES), len(ds)),
    }

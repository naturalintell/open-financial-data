"""Fetch world-bank-global-findex: World Bank Global Findex database (financial inclusion survey, source id 28).

Findex is built from nationally representative surveys of about 140,000 adults in 140+ economies (2011, 2014,
2017, 2021, 2024): account ownership, mobile money and digital payments, remittances sent/received, savings,
borrowing, and the same breakdowns by gender, age, income and education. The World Bank Indicators API serves it
as 3,313 indicators x country x year.

  indicators.json            catalogue of the 3,313 indicators (id, name)
  data/batch_NNNN.jsonl      observations for 20 indicators per file (one JSON object per country-year value)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N indicators in one request
  limit=None -> all indicators, 20 per request (resumable: finished batch files are skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.worldbank.org/v2"
SOURCE = 28
BATCH = 20


def _batch(ids):
    url = "%s/country/all/indicator/%s" % (API, ";".join(ids))
    rows, page = [], 1
    while True:
        res = http.get_json(url, params={"source": SOURCE, "format": "json", "per_page": 20000, "page": page}, timeout=180)
        if not isinstance(res, list) or len(res) < 2 or res[1] is None:
            break
        rows.extend(res[1])
        if page >= int(res[0].get("pages") or 1):
            break
        page += 1
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    cat = http.get_json(API + "/indicator", params={"source": SOURCE, "format": "json", "per_page": 5000})[1]
    (out_dir / "indicators.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
    ids = [c["id"] for c in cat]
    files, n = [str(out_dir / "indicators.json")], 0
    size = BATCH if limit is None else max(limit, 1)
    chunks = [ids[i : i + size] for i in range(0, len(ids), size)]
    if limit is not None:
        chunks = chunks[:1]
    for k, chunk in enumerate(chunks):
        dest = out_dir / "data" / ("batch_%04d.jsonl" % k)
        if not dest.exists() or limit is not None:
            rows = _batch(chunk)
            tmp = dest.with_name(dest.name + ".part")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            tmp.replace(dest)
            n += len(rows)
        files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d indicators in the catalogue" % len(ids)}

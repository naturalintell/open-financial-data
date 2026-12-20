"""Fetch hkma-open-api: Hong Kong Monetary Authority public open API (keyless JSON).

Docs: https://apidocs.hkma.gov.hk/   Base: https://api.hkma.gov.hk/public/
Datasets pulled (each paged with pagesize<=1000 and offset):
  press-releases, insight-articles, scam-alert (title, link, date; lang=en|tc|sc)
  daily/monthly statistics: er-eeri-daily, hk-interbank-ir-daily, hk-interbank-ir-endperiod, efbn-yield-daily,
  daily-figures-interbank-liquidity.

fetch(out_dir, limit=None)
  limit=N    -> first N records of each dataset
  limit=None -> every record of every dataset (resumable per dataset: finished files are skipped)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://api.hkma.gov.hk/public/"
MSB = "market-data-and-statistics/monthly-statistical-bulletin/"
DATASETS = [
    ("press-releases_en", "press-releases", {"lang": "en"}),
    ("press-releases_tc", "press-releases", {"lang": "tc"}),
    ("insight-articles_en", "insight-articles", {"lang": "en"}),
    ("scam-alert_en", "scam-alert", {"lang": "en"}),
    ("er-eeri-daily", MSB + "er-ir/er-eeri-daily", {}),
    ("hk-interbank-ir-daily", MSB + "er-ir/hk-interbank-ir-daily", {}),
    ("hk-interbank-ir-endperiod", MSB + "er-ir/hk-interbank-ir-endperiod", {}),
    ("efbn-yield-daily", MSB + "efbn/efbn-yield-daily", {}),
    ("daily-figures-interbank-liquidity", "market-data-and-statistics/daily-monetary-statistics/daily-figures-interbank-liquidity", {}),
]
PAGE = 1000


def _dump(path, params, limit, out):
    n, offset = 0, 0
    with open(out, "w", encoding="utf-8") as fh:
        while True:
            size = PAGE if limit is None else min(PAGE, limit - n)
            if size <= 0:
                break
            q = dict(params, pagesize=size, offset=offset)
            data = http.get_json(BASE + path, params=q)
            if not data.get("header", {}).get("success"):
                raise RuntimeError("HKMA API error for %s: %s" % (path, data.get("header")))
            recs = data["result"].get("records") or []
            for r in recs:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += len(recs)
            offset += len(recs)
            if len(recs) < size:
                break
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name, path, params in DATASETS:
        out = out_dir / (name + ".jsonl")
        if limit is None and out.exists():
            files.append(str(out))
            continue
        tmp = out_dir / (name + ".part")
        n = _dump(path, params, limit, tmp)
        tmp.rename(out)
        files.append(str(out))
        total += n
    return {"files": files, "records": total, "notes": "%d datasets" % len(DATASETS)}

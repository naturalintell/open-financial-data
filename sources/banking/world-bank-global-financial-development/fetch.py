"""Fetch world-bank-global-financial-development: World Bank Global Financial Development Database (GFDD, WDI source 32).

108 indicators of the size, access, efficiency and stability of banks and financial markets for ~214 economies and
regional aggregates, 1960-2021 (last updated 2022-09-23): private credit to GDP, bank deposits, branches and accounts,
net interest margin, non-performing loans, bank Z-score, capital ratios, bank concentration, stock market and bond
market depth, insurance penetration, and more.

Keyless Indicators API: v2/sources/32/indicators lists the series; v2/country/all/indicator/<id>?source=32 returns
every country-year (13,950 rows per indicator, mostly null). Only non-null observations are written, as JSON lines.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N indicators (full history for each)
  limit=None -> all 108 indicators (resumable: existing files skipped) plus indicators.json metadata
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.worldbank.org/v2"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = http.get_json(API + "/sources/32/indicators", params={"format": "json", "per_page": 500})[1]
    (out_dir / "indicators.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    files, rows = [str(out_dir / "indicators.json")], 0
    for ind in meta[: (int(limit) if limit is not None else None)]:
        iid = ind["id"]
        dest = out_dir / ("%s.jsonl" % iid)
        if dest.exists():
            files.append(str(dest))
            continue
        out, page = [], 1
        while True:
            d = http.get_json(
                API + "/country/all/indicator/" + iid, params={"format": "json", "source": 32, "per_page": 20000, "page": page}
            )
            if not isinstance(d, list) or len(d) < 2 or not d[1]:
                break
            for r in d[1]:
                if r.get("value") is not None:
                    out.append(
                        json.dumps(
                            {
                                "indicator": iid,
                                "country_iso3": r.get("countryiso3code"),
                                "country": r["country"]["value"],
                                "year": r["date"],
                                "value": r["value"],
                            },
                            ensure_ascii=False,
                        )
                    )
            if page >= int(d[0].get("pages") or 1):
                break
            page += 1
        dest.write_text("\n".join(out) + ("\n" if out else ""), encoding="utf-8")
        rows += len(out)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d indicator files, non-null observations only" % (len(files) - 1)}

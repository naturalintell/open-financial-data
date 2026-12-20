"""Fetch openfigi: the OpenFIGI (Bloomberg-run, open standard) instrument identifier database.

OpenFIGI offers three keyless JSON endpoints: /v3/mapping (identifier -> FIGIs), /v3/search (text) and
/v3/filter (enumerate instruments by exchange / market sector / security type, 100 per page with a `next`
cursor and a `total`). Enumeration uses /v3/filter, one exchange code at a time (codes from
/v3/mapping/values/exchCode). Each record: figi, name, ticker, exchCode, compositeFIGI, shareClassFIGI,
securityType, securityType2, marketSector, securityDescription.

Rate limits (documented): without an API key 25 mapping requests/min and 5 search/filter requests/min; with a
free key 250 and 20 respectively. Set OPENFIGI_API_KEY in .env to use a key (optional). Never put a key in code.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N instruments of the first exchange code(s) (US equities)
  limit=None -> every exchange code, all pages, shard file per exchange (resumable per exchange)
"""

import json
import time
from pathlib import Path

from ofd import config, http

BASE = "https://api.openfigi.com/v3"
SAMPLE_EXCH = ["US"]


def _headers():
    key = config.get("OPENFIGI_API_KEY")
    h = {"Content-Type": "application/json"}
    if key:
        h["X-OPENFIGI-APIKEY"] = key
    return h, (3.2 if key else 13.0)


def _post(path, body, headers, pause):
    time.sleep(pause)
    return http.get(BASE + path, method="POST", json_body=body, headers=headers, retries=6).json()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    headers, pause = _headers()
    if limit is None:
        exchanges = http.get_json(BASE + "/mapping/values/exchCode", headers=headers)["values"]
    else:
        exchanges = SAMPLE_EXCH
    files, n_total, notes = [], 0, []
    for ex in exchanges:
        safe = ex.replace("/", "_").replace(" ", "_")
        dest = out_dir / ("figi-%s.jsonl" % safe)
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        tmp = dest.with_suffix(".part")
        body = {"exchCode": ex}
        n = 0
        total = None
        with open(tmp, "w", encoding="utf-8") as fh:
            while True:
                res = _post("/filter", body, headers, pause)
                if "data" not in res:
                    break
                total = res.get("total", total)
                for row in res["data"]:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                    n += 1
                if limit is not None and n >= limit:
                    break
                if not res.get("next"):
                    break
                body = {"exchCode": ex, "start": res["next"]}
        tmp.replace(dest)
        files.append(str(dest))
        n_total += n
        notes.append("%s: %d of %s" % (ex, n, total))
        if limit is not None:
            break
    return {"files": files[:20], "records": n_total, "notes": "; ".join(notes[:10])}

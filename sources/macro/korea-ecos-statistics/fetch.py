"""Fetch korea-ecos-statistics: Bank of Korea ECOS (Economic Statistics System) Open API: ~800 statistical tables (rates, money, prices,
national accounts, balance of payments, flow of funds, surveys) with ~100,000 item series.

Needs a free authentication key (see manual_setup). Endpoint pattern (JSON, English): https://ecos.bok.or.kr/api/{Service}/{KEY}/json/en/{start}/{end}/{params}
  StatisticTableList/{KEY}/json/en/1/10000/                           table catalogue (STAT_CODE, STAT_NAME, CYCLE)
  StatisticItemList/{KEY}/json/en/1/10000/{STAT_CODE}                 items (series) of a table
  StatisticSearch/{KEY}/json/en/1/100000/{STAT_CODE}/{CYCLE}/{start}/{end}/{ITEM1}   observations (CYCLE A/S/Q/M/SM/D)
Saved files: catalogue/tables.json, items/{code}.json, data/{code}_{item}.json ; data/_failed.txt

fetch(out_dir, limit=None)
  limit=N    -> sample: first N searchable tables, every item of each, latest observations (first 1,000 rows per call)
  limit=None -> every searchable table, every item, full history, resumable by file
"""

import json
import time
from pathlib import Path

from ofd import config, http

BASE = "https://ecos.bok.or.kr/api"


def _svc(key, service, rng, *parts):
    url = "%s/%s/%s/json/en/%s/%s" % (BASE, service, key, rng[0], rng[1]) + "".join("/" + str(p) for p in parts)
    d = http.get_json(url, timeout=120)
    if "RESULT" in d and service not in d:
        raise http.FetchError("ECOS: %s" % json.dumps(d["RESULT"])[:150])
    return d.get(service, {})


def fetch(out_dir, limit=None):
    key = config.require("ECOS_API_KEY", "Free key: https://ecos.bok.or.kr/api/#/ (sign up, then 'Apply for authentication key')")
    out_dir = Path(out_dir)
    for sub in ("catalogue", "items", "data"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    cat = _svc(key, "StatisticTableList", (1, 10000))
    (out_dir / "catalogue" / "tables.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
    tables = [r for r in cat.get("row", []) if r.get("SRCH_YN") == "Y"]
    if not tables:
        raise RuntimeError("no searchable tables (API changed?)")
    if limit:
        tables = tables[:limit]
    files, failed, n = [str(out_dir / "catalogue" / "tables.json")], [], 0
    for t in tables:
        code, cycle = t["STAT_CODE"], t.get("CYCLE")
        try:
            items = _svc(key, "StatisticItemList", (1, 10000), code)
        except http.FetchError as e:
            failed.append("%s\t%s" % (code, str(e)[:150]))
            continue
        (out_dir / "items" / (code + ".json")).write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        for it in items.get("row", [])[: (3 if limit else None)]:
            item, cyc = it.get("ITEM_CODE"), it.get("CYCLE") or cycle
            if not cyc:
                continue
            dest = out_dir / "data" / ("%s_%s.json" % (code, item))
            if dest.exists() and not limit:
                files.append(str(dest))
                continue
            start, end = (it.get("START_TIME") or "1900"), (it.get("END_TIME") or "2099")
            try:
                d = _svc(key, "StatisticSearch", (1, 1000 if limit else 100000), code, cyc, start, end, item)
            except http.FetchError as e:
                failed.append("%s/%s\t%s" % (code, item, str(e)[:150]))
                continue
            dest.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            files.append(str(dest))
            n += len(d.get("row", []))
            time.sleep(0.1)
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {"files": files, "records": n, "notes": "%d tables, %d observations, %d failures" % (len(tables), n, len(failed))}

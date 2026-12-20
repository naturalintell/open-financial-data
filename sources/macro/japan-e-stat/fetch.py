"""Fetch japan-e-stat: e-Stat, the portal of Japan's official statistics (Statistics Bureau, 150+ ministries' surveys), REST API 3.0.

Needs a free application ID (appId), see manual_setup. Endpoints (JSON):
  getStatsList?appId=..&searchKind=1&limit=..&startPosition=..   catalogue of statistical tables (statsDataId, survey, title, cycle, date)
  getMetaInfo?appId=..&statsDataId=..                              dimensions and codes of a table
  getStatsData?appId=..&statsDataId=..&limit=100000&startPosition=..&metaGetFlg=N   observations, paged by startPosition (NEXT_KEY)
Saved files:
  catalogue/list_{n}.json      pages of the table catalogue
  meta/{statsDataId}.json      table metadata
  data/{statsDataId}.jsonl     one JSON page per line (VALUE arrays)
  data/_failed.txt

fetch(out_dir, limit=None)
  limit=N    -> sample: first N tables of the catalogue (latest first), first 1,000 observations each
  limit=None -> whole catalogue (paged 100,000 rows), every table in full, resumable by file
"""

import json
import time
from pathlib import Path

from ofd import config, http

BASE = "https://api.e-stat.go.jp/rest/3.0/app/json"


def _call(method, app_id, **params):
    params.update({"appId": app_id, "lang": "E"})
    d = http.get_json("%s/%s" % (BASE, method), params=params, timeout=300)
    root = next(iter(d.values()))
    st = root.get("RESULT", {}).get("STATUS")
    if st not in (0, 1):  # 0 = success, 1 = success with no data
        raise http.FetchError("e-Stat error %s: %s" % (st, str(root.get("RESULT", {}).get("ERROR_MSG"))[:150]))
    return root


def fetch(out_dir, limit=None):
    app_id = config.require(
        "ESTAT_APP_ID",
        "Free application ID: https://www.e-stat.go.jp/api/en/api-info/api-guide (register, then 'My page' > API function (Application ID issuance))",
    )
    out_dir = Path(out_dir)
    for sub in ("catalogue", "meta", "data"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    ids, pos, page = [], 1, 0
    while True:
        root = _call("getStatsList", app_id, limit=(limit * 2 if limit else 10000), startPosition=pos)
        (out_dir / "catalogue" / ("list_%d.json" % page)).write_text(json.dumps(root, ensure_ascii=False), encoding="utf-8")
        tinf = root.get("DATALIST_INF", {})
        tabs = tinf.get("TABLE_INF", [])
        tabs = tabs if isinstance(tabs, list) else [tabs]
        ids += [t["@id"] for t in tabs]
        nxt = tinf.get("NEXT_KEY")
        page += 1
        if limit or not nxt:
            break
        pos = int(nxt)
    if not ids:
        raise RuntimeError("no tables in the e-Stat catalogue")
    if limit:
        ids = ids[:limit]
    files, failed, n = [], [], 0
    for sid in ids:
        dest = out_dir / "data" / (sid + ".jsonl")
        if dest.exists() and not limit:
            files.append(str(dest))
            continue
        try:
            meta = _call("getMetaInfo", app_id, statsDataId=sid)
            (out_dir / "meta" / (sid + ".json")).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            pos = 1
            tmp = dest.with_name(dest.name + ".part")
            with open(tmp, "w", encoding="utf-8") as fh:
                while True:
                    root = _call(
                        "getStatsData", app_id, statsDataId=sid, metaGetFlg="N", limit=(1000 if limit else 100000), startPosition=pos
                    )
                    fh.write(json.dumps(root, ensure_ascii=False) + "\n")
                    n += 1
                    nxt = root.get("STATISTICAL_DATA", {}).get("RESULT_INF", {}).get("NEXT_KEY")
                    if limit or not nxt:
                        break
                    pos = int(nxt)
                    time.sleep(0.5)
            tmp.replace(dest)  # only a complete table counts as done (resume skips existing files)
        except (http.FetchError, KeyError, ValueError) as e:
            failed.append("%s\t%s" % (sid, str(e)[:160]))
            continue
        files.append(str(dest))
        time.sleep(0.5)
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {"files": files, "records": n, "notes": "%d tables, %d data pages, %d failures" % (len(ids), n, len(failed))}

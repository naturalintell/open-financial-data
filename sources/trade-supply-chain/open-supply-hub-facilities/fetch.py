"""Fetch open-supply-hub-facilities: Open Supply Hub production facilities (factories) linked to brands and contributors.

OS Hub is an open database of about 2.5 million production locations (name, address, coordinates, country, sector,
product types, parent company, number of workers, contributing brands and retailers). The REST API
https://opensupplyhub.org/api/facilities/ needs an API token from a free account (header
'Authorization: Token <key>'); without one every call returns 401.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N facilities (one or two pages of 50)
  limit=None -> all facilities, page by page (pageSize 50, detail=true), one jsonl per 200 pages, resumable
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://opensupplyhub.org/api/facilities/"
PAGE_SIZE = 50
CHUNK_PAGES = 200


def fetch(out_dir, limit=None):
    key = config.require("OS_HUB_API_KEY", "Free key: https://opensupplyhub.org/ (register, Settings -> API)")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    headers = {"Authorization": "Token " + key}
    page, total, files = 1, 0, []
    if not limit:  # resume: pages already written (every page but the last holds exactly PAGE_SIZE rows)
        have = sum(sum(1 for _ in open(f, encoding="utf-8")) for f in sorted(out_dir.glob("facilities_*.jsonl")))
        page = have // PAGE_SIZE + 1
        total = (page - 1) * PAGE_SIZE
        if have % PAGE_SIZE:  # drop a partial trailing page so it is re-fetched whole
            last = sorted(out_dir.glob("facilities_*.jsonl"))[-1]
            lines = open(last, encoding="utf-8").read().splitlines(True)
            open(last, "w", encoding="utf-8").writelines(lines[: len(lines) - have % PAGE_SIZE])
    count = None
    while True:
        chunk = out_dir / ("facilities_%05d.jsonl" % ((page - 1) // CHUNK_PAGES))
        data = http.get_json(API, params={"page": page, "pageSize": PAGE_SIZE, "detail": "true"}, headers=headers)
        feats = data.get("features") or []
        count = data.get("count", count)
        with open(chunk, "a", encoding="utf-8") as fh:
            for f in feats:
                fh.write(json.dumps(f, ensure_ascii=False) + "\n")
        if str(chunk) not in files:
            files.append(str(chunk))
        total += len(feats)
        page += 1
        if not feats or not data.get("next") or (limit and total >= limit):
            break
    return {"files": files, "records": total, "notes": "of %s facilities listed by the API" % count}

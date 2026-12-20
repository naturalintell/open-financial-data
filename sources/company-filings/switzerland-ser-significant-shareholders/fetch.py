"""Fetch switzerland-ser-significant-shareholders: Swiss significant shareholder disclosure notifications (SIX Exchange Regulation, Disclosure Office).

Keyless JSON API behind https://www.ser-ag.com/en/resources/notifications-market-participants/ :
  GET https://www.ser-ag.com/sheldon/significant_shareholders/v1/overview.json?pageSize=1000&pageNumber=N
Returns {"status", "totalCount", "itemList": [...]}, newest first. Page size is honoured up to at least 1000.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest notifications (one request)
  limit=None -> every notification, 1000 per page, written to page_NNNN.jsonl (resumable: finished pages skipped)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://www.ser-ag.com/sheldon/significant_shareholders/v1/overview.json"
PAGE = 1000


def _page(n, size):
    data = http.get_json(URL, params={"pageSize": size, "pageNumber": n})
    if data.get("status") != "Ok":
        raise RuntimeError("unexpected API status: %r" % data.get("status"))
    return data


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, n = [], 0, 0
    total = None
    while True:
        size = PAGE if limit is None else min(PAGE, limit)
        dest = out_dir / ("page_%04d.jsonl" % n)
        if dest.exists() and limit is None:
            items = [json.loads(x) for x in dest.read_text(encoding="utf-8").splitlines()]
        else:
            data = _page(n, size)
            total = data["totalCount"]
            items = data["itemList"]
            dest.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
        files.append(str(dest))
        rows += len(items)
        n += 1
        if limit is not None or not items or len(items) < size or (total is not None and rows >= total):
            break
    return {"files": files, "records": rows, "notes": "%s of %s notifications" % (rows, total)}

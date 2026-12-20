"""Fetch csindex-constituents-weights: China Securities Index (CSI) index master list, constituents and closing weights.

CSI (a joint venture of the Shanghai and Shenzhen exchanges) runs CSI 300, CSI 500, CSI 1000, STAR 50 and
well over a thousand other indices that Chinese and global ETFs track. For each index it publishes the
constituent list and the closing weights as xls files.
  index list (POST JSON, bilingual fields):
      https://www.csindex.com.cn/csindex-home/index-list/query-index-item
  constituents : https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/cons/<code>cons.xls
  closing weights : https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/closeweight/<code>closeweight.xls

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the index master list page 1 plus cons and closeweight xls for the first N indices
  limit=None -> the whole index list (paged) and cons + closeweight xls for every index with constituents
                (existing files skipped; not every index has both files, 404s are skipped)
"""

import json
from pathlib import Path

from ofd import http

LIST = "https://www.csindex.com.cn/csindex-home/index-list/query-index-item"
FILES = "https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/%s/%s%s.xls"
OLE = b"\xd0\xcf\x11\xe0"
BODY = {
    "sorter": {"sortField": "null", "sortOrder": None},
    "indexFilter": {
        "ifCustomized": None,
        "ifTracked": None,
        "ifWeightCapped": None,
        "indexCompliance": None,
        "hotSpot": None,
        "indexClassify": None,
        "currency": None,
        "region": None,
        "indexSeries": None,
        "undefined": None,
    },
}


def list_indices(max_n=None, page_size=100):
    out, page = [], 1
    while True:
        body = dict(BODY, pager={"pageNum": page, "pageSize": page_size})
        j = http.request(LIST, json_body=body, method="POST").json()
        rows = j.get("data") or []
        out.extend(rows)
        total = j.get("total") or 0
        if not rows or len(out) >= total or (max_n and len(out) >= max_n):
            break
        page += 1
    return out[:max_n] if max_n else out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    idx = list_indices(max_n=limit)
    (out_dir / "index_list.json").write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    files, got, miss = [str(out_dir / "index_list.json")], 0, 0
    for row in idx:
        code = row["indexCode"]
        if row.get("consNumber") in (None, "", "0", "-"):
            continue
        for kind in ("cons", "closeweight"):
            dest = out_dir / kind / ("%s%s.xls" % (code, kind))
            if not dest.exists():
                try:
                    r = http.get(FILES % (kind, code, kind))
                except http.FetchError:
                    miss += 1
                    continue
                if not r.content.startswith(OLE):  # the server answers some missing files with a JPEG/404 page
                    miss += 1
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(r.content)
            files.append(str(dest))
            got += 1
    return {"files": files[:40], "records": len(idx), "notes": "%d indices listed, %d xls files saved, %d missing" % (len(idx), got, miss)}

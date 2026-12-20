"""Fetch cn-caipan-judgments-archive: China Judgments Online (wenshu) full-text archive, 1985-2021, on archive.org.

Item https://archive.org/details/caipan: 36 yearly zips (75 GB), each holding monthly CSVs with the columns
原始链接, 案号, 案件名称, 法院, 所属地区, 案件类型, 案件类型编码, 来源, 审理程序, 裁判日期, 公开日期, 当事人, 案由, 法律依据, 全文.
(2020 is missing from the archive.)  The 案由 (cause of action) column makes a financial subset easy to select.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: reads, over HTTP Range through a remote zip, the first N rows (default 50) of one monthly CSV
                from each of two years (2012 and 2016), and writes them as rows.jsonl plus the archive file list.
  limit=None -> downloads every yearly zip (resumable). Filter by 案由 afterwards.
"""

import csv
import io
import json
import urllib.parse
from pathlib import Path

from ofd import http

ITEM = "caipan"
META = "https://archive.org/metadata/" + ITEM
DL = "https://archive.org/download/%s/%%s" % ITEM
SAMPLE_YEARS = (2012, 2016)
csv.field_size_limit(10**9)


def _rows(url, n):
    z = http.open_remote_zip(url)
    names = sorted((i for i in z.infolist() if i.filename.lower().endswith(".csv")), key=lambda i: i.filename)
    if not names:
        return []
    info = names[len(names) // 2]
    t = io.TextIOWrapper(z.open(info), encoding="utf-8", errors="replace", newline="")
    r = csv.reader(t)
    head = [h.lstrip("﻿") for h in next(r)]
    out = []
    for row in r:
        if len(row) >= len(head):
            d = dict(zip(head, row))
            d["_csv"] = info.filename
            out.append(d)
        if len(out) >= n:
            break
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = http.get_json(META)
    zips = [f for f in meta["files"] if f["name"].endswith(".zip")]
    (out_dir / "files.json").write_text(
        json.dumps([{"name": f["name"], "size": int(f.get("size", 0))} for f in zips], ensure_ascii=False), encoding="utf-8"
    )
    files = [str(out_dir / "files.json")]
    total = sum(int(f.get("size", 0)) for f in zips)
    if limit is not None:
        n = max(1, limit)
        records = 0
        p = out_dir / "rows.jsonl"
        with open(p, "w", encoding="utf-8") as fh:
            for y in SAMPLE_YEARS:
                name = "%d年裁判文书数据.zip" % y
                if not any(z["name"] == name for z in zips):
                    continue
                for d in _rows(DL % urllib.parse.quote(name), n):
                    d["_year_zip"] = name
                    fh.write(json.dumps(d, ensure_ascii=False) + "\n")
                    records += 1
        files.append(str(p))
        return {
            "files": files,
            "records": records,
            "notes": "%d yearly zips, %.1f GB in the archive item; sample rows read by Range from %s"
            % (len(zips), total / 1e9, SAMPLE_YEARS),
        }
    got = 0
    for f in sorted(zips, key=lambda f: f["name"]):
        dest = out_dir / "zips" / f["name"]
        if dest.exists() and dest.stat().st_size == int(f.get("size", -1)):
            continue
        http.download(DL % urllib.parse.quote(f["name"]), dest, timeout=900)
        files.append(str(dest))
        got += 1
    return {"files": files, "records": got, "notes": "downloaded %d yearly zips" % got}

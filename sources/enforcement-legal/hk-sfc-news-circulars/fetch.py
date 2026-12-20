"""Fetch hk-sfc-news-circulars: Hong Kong SFC press releases (news) and circulars via the SFC e-distribution JSON API.

Keyless JSON API behind https://apps.sfc.hk/edistributionWeb/ (discovered from the site's own front-end):
  POST /api/news/search      {"lang":"EN","category":"all","year":YYYY,"pageNo":0,"pageSize":500} -> {"items":[...],"total":N}
  GET  /api/news/content?refNo=<newsRefNo>&lang=EN                                                -> {"title","html",...}
  POST /api/circular/search  (same body)       GET /api/circular/content?refNo=<refNo>&lang=EN
News covers enforcement actions (newsType EF: bans, fines, prosecutions, court orders), corporate and market announcements.
Circulars are guidance to licensed corporations. English by default (lang TC available for Chinese).

fetch(out_dir, limit=None)
  limit=N    -> newest N news items and N circulars
  limit=None -> every year 1989-present, news.jsonl and circulars.jsonl, resumable (refNos already present skipped)
"""

import datetime as dt
import html as htmlmod
import json
import re
from pathlib import Path

from ofd import http

API = "https://apps.sfc.hk/edistributionWeb/api/"
KINDS = {"news": ("news", "newsRefNo", "issueDate"), "circulars": ("circular", "refNo", "releasedDate")}


def _post_json(url, body):
    return json.loads(http.request(url, json_body=body, method="POST").text)


def _text(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h or "", flags=re.S)
    h = re.sub(r"</(p|div|li|h\d|tr)>|<br\s*/?>", "\n", h)
    h = htmlmod.unescape(re.sub(r"<[^>]+>", " ", h))
    h = re.sub(r"[ \t\r\xa0]+", " ", h)
    return re.sub(r"\n\s*", "\n", h).strip()


def _items(path, year):
    d = _post_json(API + path + "/search", {"lang": "EN", "category": "all", "year": year, "pageNo": 0, "pageSize": 500})
    return d.get("items") or []


def _run(kind, out_dir, limit):
    path, key, datekey = KINDS[kind]
    out = Path(out_dir) / (kind + ".jsonl")
    done = set()
    if limit is None and out.exists():
        for line in open(out, encoding="utf-8"):
            try:
                done.add(json.loads(line)["refNo"])
            except Exception:
                pass
    n = 0
    with open(out, "w" if limit is not None else "a", encoding="utf-8") as fh:
        for year in range(dt.date.today().year, 1988, -1):
            items = sorted(_items(path, year), key=lambda i: i.get(datekey) or "", reverse=True)
            for it in items:
                ref = it[key]
                if ref in done:
                    continue
                try:
                    c = http.get_json(API + path + "/content", params={"refNo": ref, "lang": "EN"})
                except http.FetchError as e:
                    if e.status in (404, 500):
                        continue
                    raise
                rec = {
                    "refNo": ref,
                    "date": it.get(datekey),
                    "type": it.get("newsType") or it.get("postDocType"),
                    "title": c.get("title") or it.get("title"),
                    "text": _text(c.get("html")),
                    "attachments": it.get("appendixDocList"),
                }
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
                if limit is not None and n >= limit:
                    return str(out), n
    return str(out), n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for kind in KINDS:
        f, n = _run(kind, out_dir, limit)
        files.append(f)
        total += n
    return {"files": files, "records": total, "notes": "news and circulars"}

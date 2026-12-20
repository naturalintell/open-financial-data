"""Fetch korea-fsc-press-releases: Korea Financial Services Commission English press releases, 1998-present.

List: https://www.fsc.go.kr/eng/pr010101?curPage=<N>   (about 92 pages of 20, 1,831 releases)
Detail: https://www.fsc.go.kr/eng/pr010101/<id>       (title, date, full text, attachment links)
Covers FSC decisions (sanctions on financial firms, market-stabilisation measures, rule amendments, policy plans) in English.
Korean originals live under https://www.fsc.go.kr/no010101 (not fetched here).

fetch(out_dir, limit=None)
  limit=N    -> newest N releases
  limit=None -> every release, appended to releases.jsonl, resumable (ids already present skipped)
"""

import html as htmlmod
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.fsc.go.kr"
LIST = BASE + "/eng/pr010101"
ROW = re.compile(r'href="/eng/pr010101/(\d+)[^"]*"[^>]*>(.*?)</a>', re.S)


def _text(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h or "", flags=re.S)
    h = re.sub(r"</(p|div|li|h\d|tr|dd|dt)>|<br\s*/?>", "\n", h)
    h = htmlmod.unescape(re.sub(r"<[^>]+>", " ", h))
    h = re.sub(r"[ \t\r\xa0]+", " ", h)
    return re.sub(r"\n\s*", "\n", h).strip()


def _page(n):
    page = http.get_text(LIST, params={"curPage": n})
    total = re.search(r"Page\s+\d+/(\d+)", _text(page))
    items, seen = [], set()
    for rid, inner in ROW.findall(page):
        if rid in seen:
            continue
        seen.add(rid)
        items.append((rid, _text(inner)))
    return items, int(total.group(1)) if total else None


def _detail(rid):
    page = http.get_text("%s/%s" % (LIST, rid))
    a = page.find("board-view-wrap")
    b = page.find("prev-cont", a)
    seg = page[a + len("board-view-wrap") : b if b > a else len(page)]
    seg = seg.lstrip('">')
    files = [htmlmod.unescape(f) for f in re.findall(r'href="(/comm/getFile[^"]*)"', seg)]
    return _text(seg), files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "releases.jsonl"
    done = set()
    if limit is None and out.exists():
        for line in open(out, encoding="utf-8"):
            try:
                done.add(json.loads(line)["id"])
            except Exception:
                pass
    n, pages = 0, 1
    with open(out, "w" if limit is not None else "a", encoding="utf-8") as fh:
        p = 1
        while p <= pages:
            items, total = _page(p)
            pages = total or pages
            for rid, teaser in items:
                if rid in done:
                    continue
                text, files = _detail(rid)
                fh.write(json.dumps({"id": rid, "list_text": teaser, "text": text, "attachments": files}, ensure_ascii=False) + "\n")
                n += 1
                if limit is not None and n >= limit:
                    return {"files": [str(out)], "records": n, "notes": "newest releases; %s list pages exist" % pages}
            p += 1
    return {"files": [str(out)], "records": n, "notes": "%s list pages" % pages}

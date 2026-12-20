"""Fetch japan-sesc-announcements: Japan Securities and Exchange Surveillance Commission (SESC) announcements, 1998-present.

Year index pages https://www.fsa.go.jp/sesc/news/c_<YYYY>/c_<YYYY>.html list every announcement (date, title, link):
recommendations for administrative monetary penalties, criminal complaints (insider trading, market manipulation, false filings),
inspection results, court injunction petitions. Detail pages (HTML) are fetched and reduced to text; PDF links are recorded.
Language: Japanese (the SESC English site has only a handful of translated items).

fetch(out_dir, limit=None)
  limit=N    -> newest N announcements
  limit=None -> all years, about 1,370 entries, appended to announcements.jsonl, resumable (URLs already present skipped)
"""

import datetime as dt
import html as htmlmod
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.fsa.go.jp"
ENTRY = re.compile(r"<li[^>]*>(.*?)</li>", re.S)
LINK = re.compile(r'<a[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', re.S)


def _text(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S)
    h = re.sub(r"</(p|div|li|h[1-6]|tr|br)>|<br\s*/?>", "\n", h)
    h = htmlmod.unescape(re.sub(r"<[^>]+>", " ", h))
    h = re.sub(r"[ \t\r\f\v　]+", " ", h)
    return re.sub(r"\n\s*", "\n", h).strip()


def _entries(year):
    try:
        page = http.get_text("%s/sesc/news/c_%d/c_%d.html" % (BASE, year, year))
    except http.FetchError as e:
        if e.status == 404:
            return []
        raise
    out = []
    for li in ENTRY.findall(page):
        m = LINK.search(li)
        if not m or "/sesc/news/c_%d/" % year not in m.group(1) and not m.group(1).lower().endswith(".pdf"):
            continue
        date = _text(li[: m.start()])
        out.append({"year": year, "date_jp": date, "title": _text(m.group(2)), "href": m.group(1)})
    return out


def _body(href):
    if href.lower().endswith(".pdf"):
        return None
    url = href if href.startswith("http") else BASE + href
    page = http.get_text(url, max_bytes=2_000_000)
    h1 = page.find("<h1")
    if h1 < 0:
        return _text(page)
    start = page.rfind('<div class="inner">', 0, h1)
    end = page.find('<div class="inner">', h1)
    return _text(page[max(start, 0) : end if end > 0 else len(page)])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "announcements.jsonl"
    done = set()
    if limit is None and out.exists():
        for line in open(out, encoding="utf-8"):
            try:
                done.add(json.loads(line)["href"])
            except Exception:
                pass
    n = 0
    with open(out, "a" if limit is None else "w", encoding="utf-8") as fh:
        for year in range(dt.date.today().year, 1997, -1):
            for e in _entries(year):
                if e["href"] in done:
                    continue
                try:
                    e["text"] = _body(e["href"])
                except http.FetchError as err:
                    if err.status in (404, 410):
                        e["text"] = None
                    else:
                        raise
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")
                n += 1
                if limit is not None and n >= limit:
                    return {"files": [str(out)], "records": n, "notes": "newest announcements"}
    return {"files": [str(out)], "records": n, "notes": "all years"}

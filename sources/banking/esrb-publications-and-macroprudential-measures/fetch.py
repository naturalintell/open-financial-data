"""Fetch esrb-publications-and-macroprudential-measures: European Systemic Risk Board publications (2009 to present)
and its overview spreadsheets of national macroprudential measures.

Publications: ESRB's "by date" listing is assembled from yearly include fragments
(/pub/pubbydate/<year>/html/index_include.en.html). Each entry has date, category (Annual Report, Occasional Paper,
Working Paper, Advisory Scientific Committee report, Risk Dashboard, Macroprudential Bulletin, press release,
recommendation...), title, authors, abstract and the PDF or HTML link. Measures: two overview workbooks listing
every notified national macroprudential measure (capital buffers, borrower-based measures, Article 458 CRR...).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N publications (index of the current year + N documents) + the two workbooks
  limit=None -> index.jsonl of every year plus every English PDF/HTML document (resumable)
"""

import datetime as dt
import html as htmllib
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.esrb.europa.eu"
YEAR_URL = BASE + "/pub/pubbydate/%d/html/index_include.en.html"
MEASURES = [
    BASE + "/national_policy/shared/pdf/esrb.measures_overview_macroprudential_measures.xlsx",
    BASE + "/national_policy/shared/pdf/esrb.measures_overview_capital-based_measures.xlsx",
]
ENTRY = re.compile(r'(?s)<dt isoDate="([^"]+)">.*?</dt>\s*<dd>(.*?)</dd>(?=\s*<dt|\s*$)')
TAG = re.compile(r"<[^>]+>")


def _clean(s):
    return htmllib.unescape(re.sub(r"\s+", " ", TAG.sub(" ", s))).strip()


def _entries(year):
    frag = http.get_text(YEAR_URL % year)
    out = []
    for iso, body in ENTRY.findall(frag):
        cat = re.search(r'class="category">(.*?)</div>', body, re.S)
        title = re.search(r'class="title"><a href="([^"]+)"[^>]*>(.*?)</a>', body, re.S)
        if not title:
            continue
        href = title.group(1).split("?")[0]
        authors = re.search(r'class="authors">(.*?)</div>', body, re.S)
        abstract = re.search(r"<dt>Abstract</dt><dd>(.*?)</dd>", body, re.S)
        out.append(
            {
                "date": iso,
                "category": _clean(cat.group(1)) if cat else "",
                "title": _clean(title.group(2)),
                "url": href if href.startswith("http") else BASE + href,
                "authors": [_clean(a) for a in re.findall(r"<li>(.*?)</li>", authors.group(1))] if authors else [],
                "abstract": _clean(abstract.group(1)) if abstract else "",
            }
        )
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    entries = []
    for year in range(dt.date.today().year, 2008, -1):
        try:
            entries += _entries(year)
        except http.FetchError as e:
            if e.status != 404:
                raise
        if limit is not None and len(entries) >= limit:
            break
    if limit is not None:
        entries = entries[: int(limit)]
    idx = out_dir / "index.jsonl"
    idx.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8")
    files = [str(idx)]
    for u in MEASURES:
        dest = out_dir / "measures" / u.rsplit("/", 1)[-1]
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():
            http.download(u, dest)
        files.append(str(dest))
    for e in entries:
        name = e["url"].replace(BASE, "").strip("/").replace("/", "__")
        dest = out_dir / "docs" / name
        if not dest.exists():
            try:
                http.download(e["url"], dest, max_bytes=60_000_000)
            except http.FetchError as err:
                if err.status in (403, 404):
                    continue
                raise
        files.append(str(dest))
    return {"files": files[:30], "records": len(entries), "notes": "%d publications; 2 measures workbooks" % len(entries)}

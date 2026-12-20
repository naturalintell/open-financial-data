"""Fetch sebi-orders: SEBI (Securities and Exchange Board of India) enforcement orders.

Listing: https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=2&ssid=9&smid=6 shows 25 rows per request.
The site's own AJAX pager (POST /sebiweb/ajax/home/getnewslistinfo.jsp) is behind a WAF that blocks scripted POSTs, but the
same page accepts GET parameters fromDate=DD-MM-YYYY&toDate=DD-MM-YYYY and returns the first 25 orders in that window. This
fetcher therefore walks date windows and bisects any window that returns a full 25 rows until it is not truncated
(a single day with 25+ orders is accepted as is). Each row links to an order page whose <iframe> points at the PDF order
(https://www.sebi.gov.in/sebi_data/attachdocs/<mon-year>/<file>.pdf). The newest items are also in https://www.sebi.gov.in/sebirss.xml.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest N orders of the last ~60 days (listing rows, order pages and PDFs)
  limit=None -> every window since START (listing + order page + PDF per order; resumable, existing files skipped)
"""

import datetime as dt
import html
import json
import re
from pathlib import Path

from ofd import http

LIST = "https://www.sebi.gov.in/sebiweb/home/HomeAction.do"
START = dt.date(2000, 1, 1)
ROW = re.compile(r"<td>([A-Z][a-z]{2} \d{2}, \d{4})</td>\s*<td><a href=\"([^\"]+)\"[^>]*>\s*(.*?)</a>", re.S)
PDF = re.compile(r"src='https://www\.sebi\.gov\.in/web/\?file=(https://www\.sebi\.gov\.in/sebi_data/attachdocs/[^']+\.pdf)'")


def _window(d0, d1):
    page = http.get_text(
        LIST,
        params={"doListing": "yes", "sid": 2, "ssid": 9, "smid": 6, "fromDate": d0.strftime("%d-%m-%Y"), "toDate": d1.strftime("%d-%m-%Y")},
    )
    return [
        {"date": dt.datetime.strptime(d, "%b %d, %Y").date().isoformat(), "url": u, "title": html.unescape(" ".join(t.split()))}
        for d, u, t in ROW.findall(page)
    ]


def _walk(d0, d1):
    rows = _window(d0, d1)
    if len(rows) >= 25 and d0 < d1:
        mid = d0 + (d1 - d0) // 2
        return _walk(d0, mid) + _walk(mid + dt.timedelta(days=1), d1)
    return rows


def _save(url, dest):
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            http.download(url, dest, retries=2)
        except http.FetchError as e:
            if e.status in (403, 404):
                return False
            raise
    return True


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    if limit is not None:
        rows = _walk(today - dt.timedelta(days=60), today)[:limit]
    else:
        rows = []
        y, m = START.year, START.month
        while dt.date(y, m, 1) <= today:
            d0 = dt.date(y, m, 1)
            d1 = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)
            part = out_dir / ("list-%04d-%02d.json" % (y, m))
            if part.exists() and d1 < today.replace(day=1):
                rows.extend(json.load(open(part)))
            else:
                got = _walk(d0, min(d1, today))
                part.write_text(json.dumps(got, ensure_ascii=False))
                rows.extend(got)
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    seen, uniq = set(), []
    for r in rows:
        if r["url"] not in seen:
            seen.add(r["url"])
            uniq.append(r)
    idx = out_dir / "orders.jsonl"
    files, npdf = [str(idx)], 0
    with open(idx, "w", encoding="utf-8") as fh:
        for r in uniq:
            slug = r["url"].rsplit("/", 1)[1]
            html_dest = out_dir / "pages" / slug
            try:
                ok = _save(r["url"], html_dest)
            except http.FetchError:
                ok = False
            if ok:
                m = PDF.search(html_dest.read_text(encoding="utf-8", errors="replace"))
                if m:
                    r["pdf"] = m.group(1)
                    pdf_dest = out_dir / "pdf" / (m.group(1).split("attachdocs/")[1].replace("/", "__"))
                    if _save(m.group(1), pdf_dest):
                        files.append(str(pdf_dest))
                        npdf += 1
                files.append(str(html_dest))
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {
        "files": files,
        "records": len(uniq),
        "notes": "%s, %d PDFs" % ("sample window" if limit is not None else "monthly windows since 2000", npdf),
    }

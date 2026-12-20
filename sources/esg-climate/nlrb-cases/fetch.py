"""Fetch nlrb-cases: NLRB unfair-labor-practice (C) and representation (R) case records from nlrb.gov.

nlrb.gov renders case search and case pages server-side (no login, no JS needed). There is no bulk file;
the "Download CSV" button needs a browser session. So we page through
  https://www.nlrb.gov/search/case?search_term=&date_start=MM/DD/YYYY&date_end=MM/DD/YYYY&page=N
(10 cases per page, newest first) one calendar month at a time (yearly for 1980-1998), then open each case page
https://www.nlrb.gov/case/<case number> and keep its visible text (docket activity, allegations,
participants, related cases, tally/election results, related documents).

Output: cases/YYYY-MM.jsonl, one JSON object per case:
  {case_number, name, date_filed, status, location, region, detail_text}
fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N cases of the current month (same requests, stops after N)
  limit=None -> every month back to 1999 and every year 1998-1980, every case (resumable: finished months are skipped)
"""

import calendar
import datetime as dt
import html
import json
import re
from pathlib import Path

from ofd import http

SEARCH = "https://www.nlrb.gov/search/case"
CASE = "https://www.nlrb.gov/case/%s"
OLDEST_YEAR = 1980  # earliest filing date on the site (3,911 cases dated before 1999, none before 1980)
TAG = re.compile(r"(?is)<(script|style|noscript)\b.*?</\1>|<[^>]+>")
CARD = re.compile(r'(?s)<div class="wrapper-div">.*?(?=<div class="wrapper-div">|<nav|$)')


def _text(fragment):
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", fragment).replace("&nbsp;", " "))).strip()


def parse_listing(page_html):
    cases = []
    for card in CARD.findall(page_html):
        m = re.search(r'href="/case/([0-9A-Za-z-]+)">([^<]*)</a>', card)
        if not m:
            continue
        t = _text(card)
        f = lambda label, nxt, t=t: (re.search(label + r":\s*(.*?)\s*(?:" + nxt + r")", t) or [None, ""])[1]
        cases.append(
            {
                "case_number": m.group(1),
                "name": html.unescape(m.group(2)).strip(),
                "date_filed": f("Date Filed", "Status:"),
                "status": f("Status", "Location:"),
                "location": f("Location", "Region Assigned:"),
                "region": (re.search(r"Region Assigned:\s*(.*?)(?:\s+E-File|$)", t) or [None, ""])[1],
            }
        )
    return cases


def case_detail(case_number):
    page = http.get_text(CASE % case_number, timeout=90)
    t = _text(page)
    i = t.find("Case Number:")
    j = t.find("Content in Other Languages")
    return t[i : j if j > i else None] if i >= 0 else t[:5000]


def month_cases(first, last, remaining):
    """Yield listing rows for one date range, newest first, stopping after `remaining` rows if not None."""
    page = 0
    while True:
        h = http.get_text(
            SEARCH,
            params={"search_term": "", "date_start": first.strftime("%m/%d/%Y"), "date_end": last.strftime("%m/%d/%Y"), "page": page},
            timeout=90,
        )
        rows = parse_listing(h)
        if not rows:
            return
        for r in rows:
            yield r
        if len(rows) < 10:
            return
        page += 1


def _periods(today):
    """(first, last, label) newest first: monthly back to 1999, then yearly 1998..1980 (about 3,900 older cases)."""
    y, m = today.year, today.month
    while (y, m) >= (1999, 1):
        yield dt.date(y, m, 1), dt.date(y, m, calendar.monthrange(y, m)[1]), "%04d-%02d" % (y, m)
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    for y in range(1998, OLDEST_YEAR - 1, -1):
        yield dt.date(y, 1, 1), dt.date(y, 12, 31), "%04d" % y


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir) / "cases"
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    files, n = [], 0
    for first, last, label in _periods(today):
        dest = out_dir / (label + ".jsonl")
        if limit is not None or not dest.exists() or label == today.strftime("%Y-%m"):
            tmp = dest.with_suffix(".tmp")
            seen, k = set(), 0
            with open(tmp, "w", encoding="utf-8") as fh:
                for row in month_cases(first, last, None):
                    if row["case_number"] in seen:
                        continue
                    seen.add(row["case_number"])
                    row["detail_text"] = case_detail(row["case_number"])
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                    k += 1
                    if limit is not None and n + k >= limit:
                        break
            tmp.replace(dest)
            n += k
            files.append(str(dest))
        if limit is not None and n >= limit:
            break
    return {"files": files[:20], "records": n, "notes": "%d cases written (listing row + case page text)" % n}

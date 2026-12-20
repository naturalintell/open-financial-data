"""Fetch bafin-directors-dealings-mar: BaFin database of managers' transactions (Art. 19 MAR "directors' dealings").

BaFin's portal (portal.mvp.bafin.de/database/DealingsInfo/) is a session-based search form. This fetcher keeps a cookie jar,
POSTs the search form with a date window (zeitraum=3, dd.MM.yyyy) and pages through the result table (20 rows per page,
the display-tag parameter d-4000784-p, which must be sent together with the full search parameters). The portal retains only a rolling window of about the last 12 months and caps one
result set at 400 rows, so weekly windows are used and the walk stops after 10 consecutive empty weeks.

Each row: issuer, BaFin id, ISIN, person discharging managerial responsibilities (name), position/status, instrument type,
transaction type, transaction date, venue, activation (publication) timestamp.

Output: dealings/YYYY-MM-DD.jsonl (one file per week window start date).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows from the newest windows
  limit=None -> every weekly window back until the data runs out (resumable: past windows are skipped)
"""

import datetime as dt
import html
import json
import re
import time
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://portal.mvp.bafin.de/database/DealingsInfo/"
FIELDS = ["issuer", "bafin_id", "isin", "person", "position", "instrument", "transaction", "transaction_date", "venue", "activated"]


def _call(session, url, data=None):
    time.sleep(0.5)
    return session.get_text(url, data=data or None, timeout=60, retries=0)


def _rows(page):
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, flags=re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
        if len(cells) >= len(FIELDS) and re.fullmatch(r"\d+", cells[1] or ""):
            out.append(dict(zip(FIELDS, cells[: len(FIELDS)])))
    return out


def _window(first, last):
    session = http.Session()
    _call(session, BASE)
    form = {
        "emittentIsin": "",
        "emittentName": "",
        "emittentButton": "Suche Emittent",
        "meldepflichtigerName": "",
        "zeitraum": "3",
        "zeitraumVon": first.strftime("%d.%m.%Y"),
        "zeitraumBis": last.strftime("%d.%m.%Y"),
    }
    page = _call(session, BASE + "sucheForm.do", form)
    m = re.search(r"(\d+) Elemente gefunden", page)
    if not m:
        return []
    total, rows, p = int(m.group(1)), _rows(page), 1
    while len(rows) < total and p < 30:
        p += 1
        got = _rows(_call(session, BASE + "sucheForm.do?" + urllib.parse.urlencode(dict(form, **{"d-4000784-p": p}))))
        if not got:
            break
        rows += got
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir) / "dealings"
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    last = today
    files, n, empty = [], 0, 0
    while empty < 10 and last.year >= 2016:
        first = last - dt.timedelta(days=6)
        dest = out_dir / ("%s.jsonl" % first.isoformat())
        if dest.exists() and last != today and limit is None:
            files.append(str(dest))
            empty = 0
        else:
            rows = _window(first, last)
            if rows:
                empty = 0
                if limit is not None:
                    rows = rows[: limit - n]
                dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
                files.append(str(dest))
                n += len(rows)
            else:
                empty += 1
        if limit is not None and n >= limit:
            break
        last = first - dt.timedelta(days=1)
    return {"files": files[:20], "records": n, "notes": "%d transaction notifications" % n}

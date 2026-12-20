"""Fetch census-economic-indicators-calendar: Census Bureau economic indicator release schedule with exact release times.

https://www.census.gov/economic-indicators/calendar-listview.html (current year) and calendar-listview-YYYY.html
(2020 onward; earlier years return an empty page). Each row: indicator name (retail sales, durable goods, housing starts,
new home sales, trade in goods and services, construction spending, business formation...), release date, release time (ET,
usually 8:30 or 10:00) and reference period. The HTML is saved raw and also parsed into schedule-YYYY.csv.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent year pages
  limit=None -> every year page from 2020 to the next year
"""

import csv
import datetime as dt
import re
from pathlib import Path

from ofd import http

URL = "https://www.census.gov/economic-indicators/calendar-listview-%d.html"
ROW = re.compile(
    r"<tr[^>]*>\s*<td[^>]*><a href=\"([^\"]*)\">([^<]+)</a></td>\s*<td[^>]*>([^<]+)</td>\s*<td>([^<]*)</td>\s*<td>([^<]*)</td>", re.S
)


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    this = dt.date.today().year
    years = list(range(this + 1, 2019, -1))
    files, rows_total = [], 0
    for y in years[: limit + 1] if limit else years:
        html = http.get_text(URL % y)
        rows = [
            (" ".join(m.group(2).split()), m.group(3).strip(), m.group(4).strip(), m.group(5).strip(), m.group(1))
            for m in ROW.finditer(html)
        ]
        if not rows:
            continue
        (out / ("calendar-listview-%d.html" % y)).write_text(html, encoding="utf-8")
        with open(out / ("schedule-%d.csv" % y), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["indicator", "release_date", "release_time_et", "reference_period", "link"])
            w.writerows(rows)
        files.append(str(out / ("schedule-%d.csv" % y)))
        rows_total += len(rows)
    return {"files": files, "records": rows_total, "notes": "%d years, %d scheduled releases" % (len(files), rows_total)}

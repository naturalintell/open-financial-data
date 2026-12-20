"""Fetch bea-release-calendar: BEA scheduled release dates and exact release times (GDP, personal income and outlays, trade, ...).

BEA publishes its release schedule three ways, all keyless:
  /news/schedule/ics/online-calendar-subscription.ics   iCalendar feed: SUMMARY (release title), DTSTART in UTC (08:30 ET
                                                        for most releases), DURATION; covers the current and next years
  /news/schedule/full and /news/schedule/full-YYYY      HTML tables per year with date, time, type (News / Data / Research)
                                                        and a link to the release page
Past years are removed from the live site (full-2024 and earlier return an empty shell), so a scraping run should archive
the feed on a schedule; Wayback snapshots of these URLs hold earlier years.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the ICS feed plus N HTML year pages
  limit=None -> the ICS feed plus the HTML pages for every year from 2018 to next year
"""

import datetime as dt
from pathlib import Path

from ofd import http

ROOT = "https://www.bea.gov/news/schedule/"


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = []
    ics = out / "bea-release-calendar.ics"
    ics.write_bytes(http.get(ROOT + "ics/online-calendar-subscription.ics").content)
    files.append(str(ics))
    n = ics.read_text(encoding="utf-8", errors="replace").count("BEGIN:VEVENT")
    this = dt.date.today().year
    years = [this - 1, this, this + 1] + list(range(this - 2, 2017, -1))
    pages = [("full", "schedule-full-current.html")] + [("full-%d" % y, "schedule-full-%d.html" % y) for y in years]
    for path, name in pages[: limit + 1] if limit else pages:
        dest = out / name
        r = http.get(ROOT + path)
        if r.text.count("release-date") > 5:  # an empty shell means the year is gone from the live site
            dest.write_bytes(r.content)
            files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d ICS events, %d files" % (n, len(files))}

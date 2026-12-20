"""Fetch us-bls-release-calendar: BLS release schedule (CPI, Employment Situation, PPI, JOLTS ...) via the Internet Archive.

bls.gov itself answers scripted clients with HTTP 403 (Akamai), and we do not try to get around that. The Internet
Archive holds public snapshots of the same pages, so this fetcher reads those copies through the Wayback Machine
(keyless; honest User-Agent from the harness; raw bytes via the id_ URL flag):
  https://www.bls.gov/schedule/news_release/bls.ics        iCalendar feed of the whole current schedule (about 300 events)
  https://www.bls.gov/schedule/<YYYY>/home.htm             'Schedule of Selected Releases' for year YYYY (2008 onward)
  https://www.bls.gov/schedule/news_release/<YYYY>_sched.htm   older per-year release table (archived for 2008 to 2016)
For each URL the availability API picks the snapshot closest to the end of that year (the latest for the current and next
year), so the saved page is the final schedule as published. Output is raw ICS/HTML; parsing is a later stage.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the ICS feed plus the N most recent years (home.htm only)
  limit=None -> the ICS feed plus both page types for every year from 2008 to next year (resumable: existing files skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

AVAIL = "https://archive.org/wayback/available"
RAW = "https://web.archive.org/web/%sid_/%s"
BLS = "https://www.bls.gov/"


def _snapshot(path, stamp):
    d = http.get_json(AVAIL, params={"url": "www.bls.gov/" + path, "timestamp": stamp})
    c = (d.get("archived_snapshots") or {}).get("closest")
    return c["timestamp"] if c and str(c.get("status")) == "200" else None


def _save(path, stamp, dest, need):
    ts = _snapshot(path, stamp)
    if not ts:
        return False
    try:
        r = http.get(RAW % (ts, BLS + path))
    except http.FetchError:
        return False
    if need not in r.text:
        return False
    dest.write_bytes(r.content)
    return True


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    now = today.strftime("%Y%m%d")
    files, events = [], 0
    ics = out / "bls.ics"
    if ics.exists() or _save("schedule/news_release/bls.ics", now, ics, "BEGIN:VCALENDAR"):
        events = ics.read_text(encoding="utf-8", errors="replace").count("BEGIN:VEVENT")
        files.append(str(ics))
    years = list(range(today.year + 1, 2007, -1))
    for y in years[:limit] if limit else years:
        stamp = now if y >= today.year else "%d1231" % y
        for path, name, need in (
            ("schedule/%d/home.htm" % y, "schedule-%d-home.html" % y, "Schedule"),
            ("schedule/news_release/%d_sched.htm" % y, "schedule-%d-sched.html" % y, "Schedule"),
        ):
            if limit and name.endswith("sched.html"):
                continue
            dest = out / name
            if dest.exists() or _save(path, stamp, dest, need):
                files.append(str(dest))
    return {
        "files": files[:20],
        "records": events + len(files) - 1,
        "notes": "%d ICS events, %d files from Wayback snapshots of bls.gov" % (events, len(files)),
    }

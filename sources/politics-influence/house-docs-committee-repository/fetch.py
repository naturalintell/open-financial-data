"""Fetch house-docs-committee-repository: US House Committee Repository (docs.house.gov) event pages.

One page per committee event: https://docs.house.gov/Committee/Calendar/ByEvent.aspx?EventID=N
Each page names the event type (Hearing / Markup / Meeting), committee and subcommittee, date and room, the bills and
measures considered, the witness panels with titles and organisations, and links to every witness testimony, disclosure
form, CV, hearing transcript and committee print on docs.house.gov (PDF). EventIDs run from about 100000 (2013) to the
present; IDs that do not exist return a short (<9 KB) empty shell page, which the fetcher skips.

fetch(out_dir, limit=None)
  limit=N    -> sample: N consecutive event ids starting at a recent block (117600..)
  limit=None -> every id from 100000 up until 400 consecutive misses past 119000; resumable
Raw HTML is stored under events/<EventID>.html.
"""

from pathlib import Path

from ofd import http

URL = "https://docs.house.gov/Committee/Calendar/ByEvent.aspx?EventID=%d"
FIRST_ID = 100000
SAMPLE_START = 117600
MIN_BYTES = 12000  # shell pages for unused ids are ~8.7 KB


def _get(eid, dest):
    if dest.exists():
        return True
    raw = http.get(URL % eid).content
    if len(raw) < MIN_BYTES or b"Witnesses" not in raw and b"Meeting" not in raw:
        return False
    dest.write_bytes(raw)
    return True


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    d = out_dir / "events"
    d.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        eid = SAMPLE_START
        while len(files) < limit and eid < SAMPLE_START + 40 * limit:
            if _get(eid, d / ("%d.html" % eid)):
                files.append(str(d / ("%d.html" % eid)))
            eid += 1
        return {"files": files, "records": len(files), "notes": "sample: events from id %d" % SAMPLE_START}
    misses, eid = 0, FIRST_ID
    while True:
        if _get(eid, d / ("%d.html" % eid)):
            files.append(str(d / ("%d.html" % eid)))
            misses = 0
        else:
            misses += 1
            if eid > 119000 and misses >= 400:
                break
        eid += 1
    return {"files": files[:50], "records": len(files), "notes": "full crawl of event ids"}

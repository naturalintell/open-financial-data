"""Fetch pjm-data-miner: PJM Data Miner 2 API (largest US power market, 13 states plus DC).

Data Miner 2 serves feeds as JSON/CSV from https://api.pjm.com/api/v1/<feed> with a free subscription key in the
Ocp-Apim-Subscription-Key header (register at https://apiportal.pjm.com). Feeds fetched:
  da_hrl_lmps   day-ahead hourly LMPs by pnode (energy, congestion, loss components), history from 2000s
  hrl_load_metered   hourly metered load by zone
  (rt_hrl_lmps, real-time hourly LMPs, uses the same call; left out of FEEDS to keep the first crawl to day-ahead prices)
  Feeds take datetime_beginning_ept ranges ("MM/DD/YYYY HH:MM to MM/DD/YYYY HH:MM") and paging via rowCount (max 50000) and startRow.
No key, no data: the API answers 401 without the header.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the latest N days of each feed, one page of up to 50,000 rows per day
  limit=None -> every day since 2019-01-01 for each feed (all pages), resumable by file; about 190 GB of JSON, and at 6 requests per minute for non-members that is about two days of waiting for the LMPs alone
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

HOWTO = (
    "Free key: sign up at https://apiportal.pjm.com, subscribe to the 'Data Miner' product, then copy the primary key "
    "from your profile page."
)
BASE = "https://api.pjm.com/api/v1/"
FEEDS = ["da_hrl_lmps", "hrl_load_metered"]  # rt_hrl_lmps (same shape as da_hrl_lmps) can be appended; it would roughly double the volume
FIRST_DAY = dt.date(2019, 1, 1)


def _day(feed, key, day, dest):
    rng = "%s 00:00 to %s 23:59" % (day.strftime("%m/%d/%Y"), day.strftime("%m/%d/%Y"))
    rows, start = [], 1
    while True:
        d = http.get_json(
            BASE + feed,
            params={"rowCount": 50000, "startRow": start, "datetime_beginning_ept": rng, "download": "false"},
            headers={"Ocp-Apim-Subscription-Key": key},
            retries=3,
            timeout=180,
        )
        items = d.get("items", [])
        rows.extend(items)
        if len(items) < 50000:
            break
        start += 50000
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(rows, separators=(",", ":")), encoding="utf-8")
    return len(rows)


def fetch(out_dir, limit=None):
    key = config.require("PJM_API_KEY", HOWTO)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    last = dt.date.today() - dt.timedelta(days=2)
    files, rows = [], 0
    for feed in FEEDS:
        day, n = last, 0
        while day >= FIRST_DAY and (limit is None or n < limit):
            dest = out_dir / feed / ("%s_%s.json" % (feed, day.strftime("%Y%m%d")))
            if not dest.exists():
                rows += _day(feed, key, day, dest)
            files.append(str(dest))
            day -= dt.timedelta(days=1)
            n += 1
    return {"files": files[:40], "records": rows, "notes": "%d day files" % len(files)}

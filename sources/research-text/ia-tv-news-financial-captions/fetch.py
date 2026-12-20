"""Fetch ia-tv-news-financial-captions: closed-caption text of US financial television (CNBC, Bloomberg TV, Fox Business)
from the Internet Archive's TV News Archive, through the keyless GDELT TV 2.0 API.

The Archive's own caption files (archive.org/download/<id>/<id>.cc5.txt) are access-restricted (HTTP 401/403), so the full
transcripts are blocked. The GDELT TV API searches those same captions and returns ~35-second clip snippets with the
Archive show id and air time:
  https://api.gdeltproject.org/api/v2/tv/tv?query=<term> station:<CNBC|BLOOMBERG|FBC>&mode=clipgallery&format=json
        &maxrecords=250&startdatetime=YYYYMMDDHHMMSS&enddatetime=YYYYMMDDHHMMSS
Each clip: preview_url, ia_show_id, date, station, show, show_date, snippet. A station is mandatory; coverage starts
2009-07-02. Because only text around matched terms is returned, the result is a finance-term-conditioned subset of the
broadcast speech, not a complete transcript.

fetch(out_dir, limit=None)
  limit=N    -> up to N clips for one term on CNBC for one day (2024-03-01) (one request).
  limit=None -> every (station, day, term) from 2009-07-02 to 2024-06-01 (the API returns nothing later), one jsonl per station-day-term, resumable,
                5 s between requests (GDELT asks for one request per 5 s).
"""

import datetime as dt
import json
import time
from pathlib import Path

from ofd import http

API = "https://api.gdeltproject.org/api/v2/tv/tv"
STATIONS = ["CNBC", "BLOOMBERG", "FBC"]
TERMS = [
    "stocks",
    "market",
    "earnings",
    "inflation",
    "federal reserve",
    "interest rates",
    "bonds",
    "merger",
    "oil prices",
    "recession",
    "economy",
    "bank",
]
START = dt.date(2009, 7, 2)
# Observed 2026-12: the GDELT TV index returns clips up to mid-May 2024 and nothing after (empty {} for 2024-06 onward).
END = dt.date(2024, 6, 1)


def _clips(station, term, day, n=250):
    params = {
        "query": '"%s" station:%s' % (term, station) if " " in term else "%s station:%s" % (term, station),
        "mode": "clipgallery",
        "format": "json",
        "maxrecords": n,
        "startdatetime": day.strftime("%Y%m%d000000"),
        "enddatetime": day.strftime("%Y%m%d235959"),
    }
    for attempt in range(5):
        try:
            txt = http.get_text(API, params=params, timeout=120, retries=1)
        except http.FetchError as e:
            if e.status not in (429, 500, 502, 503, 504):
                raise
            time.sleep(15 * (attempt + 1))
            continue
        if txt.lstrip().startswith("{"):
            return json.loads(txt).get("clips", [])
        if "Invalid query start date" in txt or "No results" in txt:
            return []
        time.sleep(8)  # rate-limit notice or empty reply
    return []


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        day = dt.date(2024, 3, 1)
        clips = _clips("CNBC", "market", day, n=min(max(limit, 1), 250))
        dest = out_dir / ("CNBC_market_%s.jsonl" % day.strftime("%Y%m%d"))
        dest.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in clips))
        return {"files": [str(dest)], "records": len(clips), "notes": "one request: CNBC, term 'market', %s" % day}
    files, n = [], 0
    day, end = START, END
    while day <= end:
        for station in STATIONS:
            for term in TERMS:
                dest = out_dir / station / day.strftime("%Y") / ("%s_%s.jsonl" % (day.strftime("%Y%m%d"), term.replace(" ", "_")))
                if dest.exists():
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                clips = _clips(station, term, day)
                dest.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in clips))
                n += len(clips)
                if len(files) < 50:
                    files.append(str(dest))
                time.sleep(5)
        day += dt.timedelta(days=1)
    return {"files": files, "records": n, "notes": "%d caption clips" % n}

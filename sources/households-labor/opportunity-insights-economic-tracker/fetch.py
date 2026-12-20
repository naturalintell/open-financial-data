"""Fetch opportunity-insights-economic-tracker: Opportunity Insights Economic Tracker (county, city and state high-frequency series).

GitHub repo OpportunityInsights/EconomicTracker, folder data/ (csv). Keyless: one call to the GitHub contents API lists the
files, each file is downloaded from raw.githubusercontent.com (the API is rate limited to 60 calls/hour without a token, the
raw host is not). Series, each at state/county/city/national and daily/weekly level where available: consumer spending
(Affinity), employment (Paychex/Intuit/Earnin), UI claims, small-business revenue and openings (Womply), job postings
(Burning Glass), time outside home (Google Mobility), COVID cases, Zearn education, plus GeoIDs lookups and policy milestones.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first 6 csv files (alphabetical), each cut to its header plus N rows via Range
  limit=None -> every csv and csv.gz in data/ (gz kept compressed), resumable (existing files skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

API = "https://api.github.com/repos/OpportunityInsights/EconomicTracker/contents/data"
TREE = "https://github.com/OpportunityInsights/EconomicTracker/tree/main/data"
RAW = "https://raw.githubusercontent.com/OpportunityInsights/EconomicTracker/main/data/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        listing = http.get_json(API)
        items = sorted(
            (x for x in listing if x.get("type") == "file" and x["name"].lower().endswith((".csv", ".csv.gz"))), key=lambda x: x["name"]
        )
    except http.FetchError:
        # unauthenticated GitHub API quota (60/h per IP) exhausted: read the file names from the repository's HTML tree page
        html = http.get_text(TREE)
        names = sorted(set(re.findall(r'"name":"([^"]+\.csv(?:\.gz)?)"', html)))
        items = [{"name": n, "download_url": RAW + urllib.parse.quote(n)} for n in names]
    if limit is not None:
        items = [x for x in items if x["name"].endswith(".csv") and ("County" in x["name"] or "State" in x["name"])][:6]
    files, rows = [], 0
    for x in items:
        dest = out_dir / x["name"].replace(" ", "_")
        url = x.get("download_url") or (RAW + x["name"].replace(" ", "%20"))
        if limit is None:
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        raw = http.get(url, max_bytes=max(3000, limit * 300)).content
        lines = raw.decode("utf-8-sig", errors="replace").split("\n")[: limit + 1]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        rows += len(lines) - 1
    return {"files": files, "records": rows, "notes": "%d csv files listed in data/" % len(items)}

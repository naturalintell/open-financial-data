"""Fetch census-qspp-govspension-api: Census Bureau Quarterly Survey of Public Pensions (QSPP) plus the govspension/qpr APIs.

Keyless route (always runs): the QSPP quarterly table workbooks (holdings, receipts and payments of the 100 largest
state and local pension systems, 2016 Q4 onward) are served as xlsx from an open directory:
  https://www2.census.gov/programs-surveys/qspp/tables/time-series/current-release/    (one xlsx per quarter, 3 tables per quarter before 2019 Q2)
  https://www2.census.gov/programs-surveys/qspp/technical-documentation/              (API/variable documentation xlsx)

Keyed route (optional, runs only if CENSUS_API_KEY is set in .env; the Census API now redirects keyless calls to missing_key.html):
  https://api.census.gov/data/timeseries/govspension   US and state aggregates 2012..now (annual survey; derived from census-public-pensions-survey)
  https://api.census.gov/data/timeseries/eits/qpr      the same QSPP series as the xlsx, in long format
Key signup (free, by email): https://api.census.gov/data/key_signup.html

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent QSPP workbooks (plus the N most recent years of each API when a key is set)
  limit=None -> every QSPP workbook and the documentation xlsx (resumable: existing files skipped), plus the full API series if a key is set
"""

import datetime
import json
import re
import urllib.parse
from pathlib import Path

from ofd import config, http

GOV = "https://api.census.gov/data/timeseries/govspension"
QPR = "https://api.census.gov/data/timeseries/eits/qpr"
DIRS = [
    "https://www2.census.gov/programs-surveys/qspp/tables/time-series/current-release/",
    "https://www2.census.gov/programs-surveys/qspp/technical-documentation/",
]
HREF = re.compile(r'href="([^"?#/][^"?#]*\.(?:xlsx|xls|csv|pdf))"', re.I)


def _listing():
    """(url, name) of every workbook in the open directories, newest-looking names last in each dir."""
    out = []
    for d in DIRS:
        html = http.get_text(d)
        names = sorted(set(urllib.parse.unquote(h) for h in HREF.findall(html)))

        # sort key: most recent quarter first (by the Last modified column order is not parsed; sort by name year then quarter)
        def key(n):
            m = re.search(r"(20\d\d)[_]?[qQ](\d)", n)
            return (int(m.group(1)), int(m.group(2))) if m else (0, 0)

        names.sort(key=key, reverse=True)
        for n in names:
            out.append((d + urllib.parse.quote(n), "%s__%s" % (d.rstrip("/").rsplit("/", 1)[-1], n.replace(" ", "_"))))
    return out


def _api(out_dir, limit):
    key = config.get("CENSUS_API_KEY")
    if not key:
        return [], 0, "CENSUS_API_KEY not set: API series skipped (QSPP workbooks still collected)"
    this_year = datetime.date.today().year
    gov_years = list(range(this_year, 2011, -1))
    qpr_years = list(range(this_year, 1995, -1))
    if limit is not None:
        gov_years, qpr_years = gov_years[:limit], qpr_years[:limit]
    jobs = []
    for y in gov_years:
        for geo in ("us:*", "state:*"):
            jobs.append(
                (
                    GOV,
                    {"get": "NAME,GEO_ID,AGG_DESC,GOVTYPE,YEAR,AMOUNT", "for": geo, "time": str(y)},
                    "api_govspension_%s_%s.json" % (geo.split(":")[0], y),
                )
            )
    for y in qpr_years:
        jobs.append(
            (
                QPR,
                {"get": "data_type_code,time_slot_id,seasonally_adj,category_code,cell_value,error_data", "time": str(y)},
                "api_qpr_%s.json" % y,
            )
        )
    files, rows = [], 0
    for url, params, name in jobs:
        dest = out_dir / name
        if dest.exists():
            data = json.loads(dest.read_text())
        else:
            try:
                data = http.get_json(url, params=dict(params, key=key))
            except http.FetchError as e:
                if e.status in (204, 400, 404):  # year not published
                    continue
                raise
            dest.write_text(json.dumps(data))
        rows += max(0, len(data) - 1)
        files.append(str(dest))
    return files, rows, "%d API files" % len(files)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = _listing()
    if limit is not None:
        items = items[:limit]
    files = []
    for url, name in items:
        dest = out_dir / name
        if not dest.exists():
            http.download(url, dest, timeout=120)
        files.append(str(dest))
    api_files, api_rows, api_note = _api(out_dir, limit)
    return {
        "files": files + api_files,
        "records": len(files) + api_rows,
        "notes": "%d QSPP/documentation workbooks from www2.census.gov; %s" % (len(files), api_note),
    }

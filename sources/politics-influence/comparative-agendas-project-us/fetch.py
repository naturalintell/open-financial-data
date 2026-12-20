"""Fetch comparative-agendas-project-us: US datasets of the Comparative Agendas Project (UT Austin), policy-topic coded.

Files (CSV, minio.la.utexas.edu/compagendas/datasetfiles/):
  US-Legislative-congressional_bills (116 MB): every bill 1947-2016ish with Major Topic code (Banking, Finance and Domestic Commerce = 15 etc.)
  US-Legislative_congressional_hearings (27 MB), US-Legislative-crs_reports (27 MB), US-Legislative-public_laws, US-Legislative_Public_Laws_Titles
  US-Executive-executive_orders, US-executive_vetothreats, US-Exec_SOTU_2025, US-Media NYT / CQ almanac, US-Party-Rep_Platform
  US-Public-Gallups_Most_Important_Problem, US-Public-Policy_Mood2019 (public opinion), US-Judicial-supreme_court_cases, US-budget files

fetch(out_dir, limit=None)
  limit=N    -> sample: first N KiB of each file, cut at a line boundary
  limit=None -> complete files, resumable (.part)
"""

import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://minio.la.utexas.edu/compagendas/datasetfiles/"
FILES = [
    "US-Legislative-congressional_bills_19.3_3_3 (1).csv",
    "US-Legislative_congressional_hearings-21.7 (1).csv",
    "US-Legislative-crs_reports_26.1.csv",
    "US-Legislative-public_laws_20.1_8.csv",
    "US-Legislative_Public_Laws_Titles_20.4.csv",
    "US-Executive-executive_orders_26.1.csv",
    "US-executive_vetothreats_21.1.csv",
    "US-Exec_SOTU_2025.csv",
    "US-Media-congressional_quarterly_almanac_19.3.csv",
    "US-Media_NYTimesIndex_16.1.csv",
    "US-Media-NYTimes_front_page_19.3.csv",
    "US-Party-Rep_Platform_19.3_0.csv",
    "US-Public-Gallups_Most_Important_Problem-21.3.csv",
    "US-Public-Policy_Mood2019-19.3_proportion.csv",
    "US-Judicial-supreme_court_cases_23.1.csv",
    "US-budget-tax_expenditures-18.1.csv",
    "US-Budget-policy_crosswalk_19.2.csv",
    "US-Public-Encyclopedia_of_Associations_16.1.csv",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name in FILES:
        url = BASE + urllib.parse.quote(name)
        dest = out_dir / name.replace(" ", "_")
        if limit is None:
            if not dest.exists():
                http.download(url, dest)
        else:
            raw = http.get(url, max_bytes=limit * 1024).content
            if b"\n" in raw and len(raw) >= limit * 1024:
                raw = raw[: raw.rindex(b"\n") + 1]
            dest.write_bytes(raw)
            rows += raw.count(b"\n")
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "limit = KiB per file in sample mode"}

"""Fetch indeed-hiring-lab-job-postings: Indeed Hiring Lab job postings and posted-wage trackers (CC BY 4.0).

Daily job-postings index (Feb 2020 = 100) for the US and ~10 other economies, with sector, state, metro and region breakdowns, from
github.com/hiring-lab/job_postings_tracker, plus posted wage growth by country and sector from github.com/hiring-lab/indeed-wage-tracker.
Files are read from raw.githubusercontent.com with a fixed path list (no GitHub API quota used).

fetch(out_dir, limit=None)
  limit=N    -> sample: first N rows of three of the csv files
  limit=None -> every csv listed in FILES, resumable
"""

from pathlib import Path

from ofd import http

RAW = "https://raw.githubusercontent.com/hiring-lab/{repo}/{branch}/{path}"
POSTINGS = [
    "AU/aggregate_job_postings_AU.csv",
    "AU/job_postings_by_sector_AU.csv",
    "AU/regional_au.csv",
    "CA/aggregate_job_postings_CA.csv",
    "CA/job_postings_by_sector_CA.csv",
    "CA/metro_job_postings_CA.csv",
    "CA/provincial_postings_ca.csv",
    "DE/aggregate_job_postings_DE.csv",
    "DE/job_postings_by_sector_DE.csv",
    "DE/regional_de.csv",
    "EA/aggregate_job_postings_EA.csv",
    "ES/aggregate_job_postings_ES.csv",
    "FR/aggregate_job_postings_FR.csv",
    "FR/job_postings_by_sector_FR.csv",
    "FR/regional_fr.csv",
    "GB/aggregate_job_postings_GB.csv",
    "GB/city_postings_gb.csv",
    "GB/job_postings_by_sector_GB.csv",
    "GB/regional_gb.csv",
    "IE/aggregate_job_postings_IE.csv",
    "IE/regional_ie.csv",
    "IT/aggregate_job_postings_IT.csv",
    "NL/aggregate_job_postings_NL.csv",
    "US/aggregate_job_postings_US.csv",
    "US/job_postings_by_sector_US.csv",
    "US/metro_job_postings_us.csv",
    "US/state_job_postings_us.csv",
    "sector-job-title-examples.csv",
]
WAGES = ["posted-wage-growth-by-country.csv", "posted-wage-growth-by-sector.csv"]
FILES = [("job_postings_tracker", "master", p) for p in POSTINGS] + [("indeed-wage-tracker", "main", p) for p in WAGES]
SAMPLE = ("US/aggregate_job_postings_US.csv", "US/job_postings_by_sector_US.csv", "posted-wage-growth-by-country.csv")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    todo = FILES if limit is None else [f for f in FILES if f[2] in SAMPLE]
    for repo, branch, path in todo:
        url = RAW.format(repo=repo, branch=branch, path=path)
        dest = out_dir / repo / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if limit is not None:
            text = http.get(url, max_bytes=max(2000, limit * 120)).text
            lines = text.split("\n")[: limit + 1]
            dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
            rows += len(lines) - 1
        else:
            if not dest.exists():
                http.download(url, dest)
            rows += dest.read_bytes().count(b"\n")
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d csv files" % len(files)}

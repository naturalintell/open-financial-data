"""Fetch opportunity-insights-atlas: Opportunity Insights place-level mobility data (Opportunity Atlas, county/CZ outcomes, social capital).

Files from https://opportunityinsights.org/data/ (static csv, keyless):
  tract_outcomes_simple.csv      adult outcomes of children raised in each census tract (income rank, incarceration), by race/sex
  tract_covariates.csv           tract-level covariates (poverty, income, share by race, housing, employment, commute)
  county_outcomes_simple.csv, cz_outcomes_simple.csv, cz_outcomes.csv, cty_covariates.csv
  national_percentile_outcomes.csv, pctile_to_dollar_cw.csv, cty_cz_st_crosswalk.csv  (county-commuting zone-state crosswalk)
  social_capital_county.csv, social_capital_zip.csv  (Social Capital Atlas, hosted on data.humdata.org)
The multi-GB full tract_outcomes.zip (about 2.6 GB zipped) is deliberately not fetched: it does not honour Range requests
and its uncompressed size could not be measured; add it to FILES for the complete 4,000-column tract table.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: header plus N rows of every file (Range request on the first ~N*1,500 bytes)
  limit=None -> every file in full, resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

OI = "https://opportunityinsights.org/wp-content/uploads/"
HX = "https://data.humdata.org/dataset/85ee8e10-0c66-4635-b997-79b6fad44c71/resource/"
FILES = [
    ("tract_outcomes_simple.csv", OI + "2018/10/tract_outcomes_simple.csv"),
    ("tract_covariates.csv", OI + "2018/10/tract_covariates.csv"),
    ("county_outcomes_simple.csv", OI + "2018/10/county_outcomes_simple.csv"),
    ("cz_outcomes_simple.csv", OI + "2018/10/cz_outcomes_simple.csv"),
    ("cz_outcomes.csv", OI + "2018/10/cz_outcomes.csv"),
    ("cty_covariates.csv", OI + "2018/12/cty_covariates.csv"),
    ("national_percentile_outcomes.csv", OI + "2018/10/national_percentile_outcomes.csv"),
    ("pctile_to_dollar_cw.csv", OI + "2018/10/pctile_to_dollar_cw.csv"),
    ("cty_cz_st_crosswalk.csv", OI + "2018/04/cty_cz_st_crosswalk.csv"),
    ("social_capital_county.csv", HX + "ec896b64-c922-4737-b759-e4bd7f73b8cc/download/social_capital_county.csv"),
    ("social_capital_zip.csv", HX + "ab878625-279b-4bef-a2b3-c132168d536e/download/social_capital_zip.csv"),
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name, url in FILES:
        dest = out_dir / name
        if limit is None:
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        raw = http.get(url, max_bytes=max(5000, limit * 1500)).content
        lines = raw.decode("utf-8-sig", errors="replace").split("\n")[: limit + 1]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        rows += len(lines) - 1
    return {"files": files, "records": rows, "notes": "%d csv files" % len(FILES)}

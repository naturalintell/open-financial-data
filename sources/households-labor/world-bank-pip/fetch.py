"""Fetch world-bank-pip: World Bank Poverty and Inequality Platform (PIP) estimates via the open PIP API.

https://api.worldbank.org/pip/v1/pip?country=all&year=all&povline=P&fill_gaps=B&format=csv : poverty headcount, gap, severity, Watts, mean, median, Gini, MLD,
polarisation and decile shares for ~170 countries from household surveys. Also pip-grp (regional and global aggregates) and aux tables (countries, gdp, cpi, ppp,
pop, poverty_lines, survey_means, interpolated_means, ...). Keyless.

fetch(out_dir, limit=None)
  limit=N    -> sample: survey-year estimates for the first N countries at the default $3.00 line, plus small aux tables
  limit=None -> survey-year and interpolated (fill_gaps) estimates at poverty lines 3.00, 4.20 and 8.30 (2021 PPP), pip-grp, all aux tables
"""

from pathlib import Path

from ofd import http

API = "https://api.worldbank.org/pip/v1/"
LINES = ["3.00", "4.20", "8.30"]
AUX = [
    "countries",
    "regions",
    "country_coverage",
    "cpi",
    "gdp",
    "pop",
    "ppp",
    "poverty_lines",
    "survey_means",
    "interpolated_means",
    "incgrp_coverage",
    "dictionary",
    "indicators",
    "framework",
]


def _save(path, url, params):
    text = http.get(url, params=params).text
    path.write_text(text, encoding="utf-8")
    return text.count("\n")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        countries = [
            l.split(",")[0] for l in http.get(API + "aux", params={"table": "countries", "format": "csv"}).text.splitlines()[1 : limit + 1]
        ]
        dest = out_dir / "pip_survey_sample.csv"
        rows += _save(
            dest, API + "pip", {"country": ",".join(countries), "year": "all", "povline": "3.00", "fill_gaps": "false", "format": "csv"}
        )
        files.append(str(dest))
        for t in ("countries", "poverty_lines", "ppp"):
            d = out_dir / ("aux_%s.csv" % t)
            _save(d, API + "aux", {"table": t, "format": "csv"})
            files.append(str(d))
        return {"files": files, "records": rows, "notes": "countries: %s" % ",".join(countries)}
    for line in LINES:
        for gaps in ("false", "true"):
            dest = out_dir / ("pip_povline%s_fillgaps_%s.csv" % (line, gaps))
            if not dest.exists():
                rows += _save(dest, API + "pip", {"country": "all", "year": "all", "povline": line, "fill_gaps": gaps, "format": "csv"})
            files.append(str(dest))
    dest = out_dir / "pip_grp_povline3.00.csv"
    if not dest.exists():
        rows += _save(dest, API + "pip-grp", {"country": "all", "year": "all", "povline": "3.00", "format": "csv"})
    files.append(str(dest))
    for t in AUX:
        dest = out_dir / ("aux_%s.csv" % t)
        if not dest.exists():
            rows += _save(dest, API + "aux", {"table": t, "format": "csv"})
        files.append(str(dest))
    return {
        "files": files,
        "records": rows,
        "notes": "pass server-side version param (e.g. version=20260922_2021_01_02_PROD) to pin a release",
    }

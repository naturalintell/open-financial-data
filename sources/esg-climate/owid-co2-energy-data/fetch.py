"""Fetch owid-co2-energy-data: Our World in Data's compiled country-year CO2 / greenhouse gas / energy datasets.

owid-co2-data.csv (about 50k country-year rows x 79 columns: CO2 by source, per capita, cumulative, GHG, temperature
response, GDP and population) and owid-energy-data.csv (energy mix, electricity, prices proxies by country-year), with
their codebooks. Built from Global Carbon Project, Climate Watch, Energy Institute, Ember and others.
Official repos: github.com/owid/co2-data and github.com/owid/energy-data; the CSVs are served from OWID's public bucket.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the same four files, data CSVs cut to the first N rows
  limit=None -> complete files
"""

from pathlib import Path

from ofd import http

FILES = {
    "owid-co2-data.csv": "https://nyc3.digitaloceanspaces.com/owid-public/data/co2/owid-co2-data.csv",
    "owid-co2-codebook.csv": "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-codebook.csv",
    "owid-energy-data.csv": "https://nyc3.digitaloceanspaces.com/owid-public/data/energy/owid-energy-data.csv",
    "owid-energy-codebook.csv": "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-codebook.csv",
}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name, url in FILES.items():
        text = http.get_text(url, timeout=120)
        lines = text.splitlines()
        if limit is not None and "codebook" not in name:
            lines = lines[: limit + 1]
        dest = out_dir / name
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        rows += max(0, len(lines) - 1)
    return {"files": files, "records": rows, "notes": "country-year rows incl. codebook rows"}

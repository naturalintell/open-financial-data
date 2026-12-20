"""Fetch fema-national-risk-index: FEMA National Risk Index tables (expected annual loss by hazard, county and tract).

The NRI scores 18 natural hazards (hurricane, riverine flood, coastal flood, tornado, wildfire, earthquake, hail,
winter weather, drought...) for every US county and census tract: exposure, annualised frequency, historic loss
ratio, expected annual loss in dollars (building, population, agriculture), social vulnerability, community
resilience and the overall risk index. Built partly from NOAA Storm Events, SHELDUS-type loss history and
FEMA NFIP claims, so it ties the insurance data to place.

The OpenFEMA NRI page lists zips of tables (CSV), shapefiles and file geodatabases for tracts, counties, states and
tribal areas. Only the CSV table zips and the data dictionary are fetched; GIS formats hold the same attributes.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest tables (states, tribal counties, counties first)
  limit=None -> all table zips plus the data dictionary (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.fema.gov/about/openfema/data-sets/national-risk-index-data"
TABLE = re.compile(r'href="(https://www\.fema\.gov/about/reports-and-data/openfema/nri/[^"]*?/NRI_Table_[A-Za-z_]+\.zip)"')
DOCS = re.compile(r'href="(https://www\.fema\.gov/about/reports-and-data/openfema/nri/[^"]*?\.(?:csv|pdf))"')
ORDER = {"States": 0, "Tribal_Counties": 1, "Counties": 2, "CensusTracts": 3}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    tables = sorted(set(TABLE.findall(html)), key=lambda u: ORDER.get(re.search(r"NRI_Table_(.+)\.zip", u).group(1), 9))
    if not tables:
        raise RuntimeError("no NRI table zips found on %s; layout may have changed" % PAGE)
    if limit is not None:
        tables = tables[:limit]
    urls = tables + (sorted(set(DOCS.findall(html))) if limit is None else [])
    files, nbytes = [], 0
    for url in urls:
        dest = out_dir / url.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %d bytes; records counts files" % (len(files), nbytes)}

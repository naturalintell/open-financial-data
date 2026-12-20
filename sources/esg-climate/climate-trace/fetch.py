"""Fetch climate-trace: Climate TRACE facility-level emissions inventory (power, manufacturing, oil and gas, mining, transport, buildings, waste, F-gases): asset emissions per month with owners.

Climate TRACE publishes one zip per sector (all gases-in-CO2e-100yr: emissions per source per month,
ownership, confidence, country totals) under downloads.climatetrace.org/latest/sector_packages/co2e_100yr/.
fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N data rows of the main CSV kinds (sources, ownership, confidence, country totals) of the first zip, via HTTP Range
                (zip is NOT downloaded)
  limit=None -> every sector zip saved as-is (resumable: finished zips are skipped)
"""

import io
from pathlib import Path

from ofd import http

BASE = "https://downloads.climatetrace.org/latest/sector_packages/co2e_100yr/"
SECTORS = [
    "power",
    "manufacturing",
    "fossil_fuel_operations",
    "mineral_extraction",
    "transportation",
    "buildings",
    "waste",
    "fluorinated_gases",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for sector in SECTORS:
        url = BASE + sector + ".zip"
        if limit is None:
            dest = out_dir / (sector + ".zip")
            if not dest.exists():
                http.download(url, dest, timeout=900)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        members = [i for i in z.infolist() if i.filename.startswith("DATA/") and i.filename.endswith(".csv")]
        picked = []
        for kind in ("_emissions_sources_v", "_emissions_sources_ownership_", "_emissions_sources_confidence_", "_country_emissions_"):
            hit = [m for m in members if kind in m.filename]
            if hit:
                picked.append(hit[0])
        for info in picked:
            dest = out_dir / sector / Path(info.filename).name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(dest, "w", encoding="utf-8") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                    if i > limit:
                        break
                    fh.write(line)
                    rows += 1 if i else 0
            files.append(str(dest))
        break  # sample mode: one sector is enough
    return {"files": files[:30], "records": rows, "notes": "%d %s" % (len(files), "zip files" if limit is None else "sampled CSVs")}

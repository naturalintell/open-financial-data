"""Fetch open-power-system-data: Open Power System Data (OPSD) packages.

https://data.open-power-system-data.org/<package>/latest/<file> redirects to the current release. Files fetched:
  time_series/time_series_60min_singleindex.csv   hourly load, day-ahead prices, wind and solar generation, 2015-present
                                                  (also 15min and 30min variants), ENTSO-E and TSO sourced
  conventional_power_plants/conventional_power_plants_EU.csv
  renewable_power_plants/renewable_power_plants_DE.csv   German renewable plant register (EEG), 345 MB
  national_generation_capacity/national_generation_capacity_stacked.csv
  weather_data/weather_data.csv                   MERRA-2 derived gridded weather, 234 MB

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files in the list below, each cut at 4 MB
  limit=None -> every file in full (about 870 MB), resumable by file
"""

from pathlib import Path

from ofd import http

BASE = "https://data.open-power-system-data.org/"
FILES = [
    "time_series/latest/time_series_60min_singleindex.csv",
    "conventional_power_plants/latest/conventional_power_plants_EU.csv",
    "national_generation_capacity/latest/national_generation_capacity_stacked.csv",
    "renewable_power_plants/latest/renewable_power_plants_DE.csv",
    "time_series/latest/time_series_30min_singleindex.csv",
    "time_series/latest/time_series_15min_singleindex.csv",
    "weather_data/latest/weather_data.csv",
]
SAMPLE_BYTES = 4_000_000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for rel in FILES[:limit] if limit else FILES:
        dest = out_dir / rel.replace("/latest/", "__")
        if not (dest.exists() and dest.stat().st_size > 0):
            http.download(BASE + rel, dest, max_bytes=SAMPLE_BYTES if limit else None, retries=3)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %d bytes" % (len(files), nbytes)}

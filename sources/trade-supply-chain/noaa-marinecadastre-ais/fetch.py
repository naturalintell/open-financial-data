"""Fetch noaa-marinecadastre-ais: US AIS vessel position broadcasts (MarineCadastre / NOAA Office for Coastal Management).

One zip per day: https://coast.noaa.gov/htdata/CMSP/AISDataHandler/<YYYY>/AIS_<YYYY>_<MM>_<DD>.zip containing one CSV
(MMSI, BaseDateTime, LAT, LON, SOG, COG, Heading, VesselName, IMO, CallSign, VesselType, Status, Length, Width, Draft,
Cargo, TransceiverClass); ~300 MB zip / ~900 MB csv per day. Each year has an index page listing its files
(https://coast.noaa.gov/htdata/CMSP/AISDataHandler/<YYYY>/index.html). 2009-2014 are split into per-zone files and their
names follow the index; the fetcher takes names from the index, so it needs no name logic.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N data rows of the first file of the newest year whose files are downloadable,
                read inside the remote zip with HTTP Range (the 300 MB zip is not downloaded)
  limit=None -> downloads every file listed in every year index, newest year first, resumable. This is ~1 TB: set env
                AIS_YEARS=2023,2022 to restrict years.
"""

import os
import re
from pathlib import Path

from ofd import http

BASE = "https://coast.noaa.gov/htdata/CMSP/AISDataHandler/%s/"
YEARS = list(range(2025, 2008, -1))


def _index(year):
    try:
        html = http.get_text(BASE % year + "index.html")
    except http.FetchError:
        return []
    return sorted(set(re.findall(r'href="(AIS_[^"]+\.zip)"', html)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wanted = [int(y) for y in os.environ["AIS_YEARS"].split(",")] if os.environ.get("AIS_YEARS") else YEARS
    files, records = [], 0
    for year in wanted:
        names = _index(year)
        if not names:
            continue
        if limit is not None:
            for name in names:
                url = BASE % year + name
                try:
                    z = http.open_remote_zip(url)
                except http.FetchError:
                    continue  # listed but not downloadable (seen for 2024 at test time)
                member = z.namelist()[0]
                dest = out_dir / ("sample_" + member)
                n = 0
                with z.open(member) as src, open(dest, "wb") as out:
                    for line in src:
                        out.write(line)
                        n += 1
                        if n > limit:
                            break
                return {
                    "files": [str(dest)],
                    "records": n - 1,
                    "notes": "first rows of %s (%d bytes uncompressed in zip)" % (name, z.getinfo(member).file_size),
                }
            continue
        for name in names:
            dest = out_dir / str(year) / name
            if not dest.exists():
                try:
                    http.download(BASE % year + name, dest)
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
            files.append(str(dest))
    return {"files": files[:30], "records": records, "notes": "%d files" % len(files)}

"""Fetch jodi-oil-gas: JODI (Joint Organisations Data Initiative) world oil and gas statistics.

JODI, run by the IEF with APEC, Eurostat, GECF, IEA, OLADE, OPEC and UNSD, collects monthly oil
(crude, products: production, trade, refinery intake, stocks, demand) and natural gas data from
over 100 countries covering about 90% of world supply and demand. Bulk CSV zips (keyless):
  https://www.jodidata.org/_resources/files/downloads/oil-data/world_primary_csv.zip     (23.6 MB)
  https://www.jodidata.org/_resources/files/downloads/oil-data/world_secondary_csv.zip   (58.8 MB)
  https://www.jodidata.org/_resources/files/downloads/gas-data/jodi_gas_csv_beta.zip     (0.7 MB)
The oil data-downloads page also links per-year CSVs (annual-csv/primary|secondary/YYYY.csv), not needed.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N data rows of each of the three CSV members, streamed from the remote zips
  limit=None -> the three zips saved as-is (about 83 MB, resumable)
"""

import io
from pathlib import Path

from ofd import http

BASE = "https://www.jodidata.org/_resources/files/downloads/"
ZIPS = ["oil-data/world_primary_csv.zip", "oil-data/world_secondary_csv.zip", "gas-data/jodi_gas_csv_beta.zip"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for rel in ZIPS:
        url = BASE + rel
        name = rel.rsplit("/", 1)[1]
        if limit is None:
            dest = out_dir / name
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            n += 1
            continue
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        dest = out_dir / (name.replace(".zip", "") + ".head.csv")
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                n += 1
        files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d JODI files (%s)" % (len(files), "rows sampled" if limit else "zips saved")}

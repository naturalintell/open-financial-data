"""Fetch wri-global-power-plant-database: WRI Global Power Plant Database v1.3 (about 35,000 power plants in 167 countries:
capacity, primary fuel, owner, commissioning year, generation estimates, plus links to WEPP / GEO / GPPD ids).

One zip from the WRI data portal (CC BY 4.0). Saved as published and the CSV inside is also extracted.
fetch(out_dir, limit=None)
  limit=N    -> same download (4 MB); the extracted CSV is cut to the first N rows
  limit=None -> complete CSV
"""

import io
import zipfile
from pathlib import Path

from ofd import http

URL = "https://wri-dataportal-prod.s3.amazonaws.com/manual/global_power_plant_database_v_1_3.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "global_power_plant_database_v_1_3.zip"
    if not raw.exists():
        http.download(URL, raw)
    files, rows = [str(raw)], 0
    with zipfile.ZipFile(raw) as z:
        for name in z.namelist():
            if not name.lower().endswith((".csv", ".txt", ".md", ".pdf")) or name.endswith("/"):
                continue
            dest = out_dir / Path(name).name
            if name.lower().endswith(".csv"):
                lines = io.TextIOWrapper(z.open(name), encoding="utf-8", errors="replace").read().splitlines()
                if limit is not None:
                    lines = lines[: limit + 1]
                dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
                rows += len(lines) - 1
            elif not name.lower().endswith(".pdf"):
                dest.write_bytes(z.read(name))
            else:
                continue
            files.append(str(dest))
    return {"files": files, "records": rows, "notes": "plant rows"}

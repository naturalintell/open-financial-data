"""Fetch bis-otc-derivatives-statistics: BIS derivatives statistics bulk files.

The BIS Data Portal publishes full-dataset zips (flat CSV, SDMX series per row) at
https://data.bis.org/static/bulk/{DATASET}_csv_flat.zip. Three datasets are fetched:
  WS_OTC_DERIV2   OTC derivatives outstanding (semi-annual survey, notional amounts and gross market values
                  by risk category, instrument, counterparty, maturity, currency, sector, reporting country)
  WS_DER_OTC_TOV  OTC derivatives turnover (triennial survey, by instrument, currency, counterparty, country)
  WS_XTD_DERIV    Exchange-traded derivatives (futures and options turnover and open interest by contract group)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N datasets (zips of 1.5 to 14 MB), the first 5,000 CSV rows of each, read through HTTP Range (no full zip download)
  limit=None -> all three zips in full (about 19 MB), unzipped CSV extracted as well (resumable)
"""

import zipfile
from pathlib import Path

from ofd import http

BASE = "https://data.bis.org/static/bulk/%s_csv_flat.zip"
DATASETS = ["WS_XTD_DERIV", "WS_OTC_DERIV2", "WS_DER_OTC_TOV"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = DATASETS[:limit] if limit else DATASETS
    files, rows, notes = [], 0, []
    for ds in names:
        url = BASE % ds
        dest = out_dir / (ds + ".csv")
        if limit:
            # sample: read the head of the CSV member through HTTP Range, no full zip download
            z = http.open_remote_zip(url)
            info = next(i for i in z.infolist() if i.filename.lower().endswith(".csv"))
            n = 0
            with z.open(info) as src, open(dest, "wb") as dst:
                for line in src:
                    dst.write(line)
                    n += 1
                    if n > 5000:
                        break
            rows += n - 1
            notes.append("%s: %d rows (truncated), %d bytes unzipped" % (ds, n - 1, info.file_size))
            files.append(str(dest))
            continue
        zpath = out_dir / (ds + "_csv_flat.zip")
        if not zpath.exists() or zpath.stat().st_size == 0:
            http.download(url, zpath, retries=3, timeout=600)
        files.append(str(zpath))
        with zipfile.ZipFile(zpath) as z:
            for info in z.infolist():
                if not info.filename.lower().endswith(".csv"):
                    continue
                if dest.exists() and dest.stat().st_size == info.file_size:
                    n = sum(1 for _ in open(dest, "rb"))
                else:
                    n = 0
                    with z.open(info) as src, open(dest, "wb") as dst:
                        for line in src:
                            dst.write(line)
                            n += 1
                rows += n - 1
                notes.append("%s: %d rows, %d bytes unzipped" % (ds, n - 1, info.file_size))
                files.append(str(dest))
                break
    return {"files": files, "records": rows, "notes": "; ".join(notes)}

"""Fetch usda-fas-psd: USDA Foreign Agricultural Service Production, Supply and Distribution (PSD) Online.

PSD is USDA's world agricultural commodity balance database: for each commodity (wheat, corn, rice,
soybeans and products, cotton, sugar, coffee, meat, dairy, ...), country and marketing year,
production, imports, exports, domestic consumption, ending stocks, area and yield, with the
USDA-estimated values as revised through time. It is the data behind the world tables of the WASDE.
One keyless bulk file holds everything:
  https://apps.fas.usda.gov/psdonline/downloads/psd_alldata_csv.zip   (10 MB zipped, 202 MB CSV)
(commodity-group subsets psd_grains_pulses_csv.zip, psd_oilseeds_csv.zip, psd_coffee_csv.zip... are
subsets of the same file and are not fetched).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N data rows, streamed from the remote zip via Range requests
  limit=None -> the whole zip saved as-is (single 10 MB file)
"""

import io
from pathlib import Path

from ofd import http

URL = "https://apps.fas.usda.gov/psdonline/downloads/psd_alldata_csv.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "psd_alldata_csv.zip"
        http.download(URL, dest)
        return {"files": [str(dest)], "records": 1, "notes": "full zip, %d bytes" % dest.stat().st_size}
    z = http.open_remote_zip(URL)
    member = z.namelist()[0]
    dest = out_dir / "psd_alldata.head.csv"
    n = 0
    with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
        for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
            if i > limit:
                break
            fh.write(line)
            n += 1
    return {"files": [str(dest)], "records": max(0, n - 1), "notes": "first %d rows of %s" % (limit, member)}

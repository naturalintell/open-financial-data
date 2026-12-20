"""Fetch fda-orange-book: FDA Orange Book data files (approved drug products, patents, exclusivities).

One zip (about 1.1 MB) at https://www.fda.gov/media/76860/download holds three tilde-delimited text files:
  products.txt     approved products (ingredient, dosage form, trade name, applicant, NDA/ANDA number, TE code, approval date, RLD)
  patent.txt       Orange-Book-listed patents per product (patent number, expiry, substance/product flags, use code)
  exclusivity.txt  regulatory exclusivities per product (code and expiry date)
The files are rebuilt monthly. The publisher serves only the current month; the zip is stored with the fetch date.

fetch(out_dir, limit=None)  limit is ignored: the whole dataset is one small file, so sample == full.
"""

import datetime as dt
import zipfile
from pathlib import Path

from ofd import http

URL = "https://www.fda.gov/media/76860/download"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.date.today().strftime("%Y%m%d")
    dest = out_dir / ("orange-book-%s.zip" % stamp)
    http.download(URL, dest)
    files, counts = [str(dest)], {}
    with zipfile.ZipFile(dest) as z:
        for name in z.namelist():
            target = out_dir / name
            target.write_bytes(z.read(name))
            files.append(str(target))
            counts[name] = max(0, z.read(name).count(b"\n") - 1)
    return {"files": files, "records": sum(counts.values()), "notes": "rows per file: %s" % counts}

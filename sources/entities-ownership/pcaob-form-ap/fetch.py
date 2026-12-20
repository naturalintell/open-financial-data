"""Fetch pcaob-form-ap: PCAOB AuditorSearch / Form AP data (who audited whom, signed by which engagement partner).

PCAOB publishes the entire Form AP data set as one zip, FirmFilings.zip (refreshed daily, ~13 MB),
holding FirmFilings.csv with ~62 columns per filing. The public AuditorSearch page links to it;
pcaobus.org itself is behind a Cloudflare challenge but assets.pcaobus.org serves the file directly.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: header + first N rows of the CSV (the zip is small, so it is read
                whole into memory, no extra requests)
  limit=None -> the complete zip saved as-is
"""

import io
import zipfile
from pathlib import Path

from ofd import http

URL = "https://assets.pcaobus.org/firm-filings/FirmFilings.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "FirmFilings.zip"
        http.download(URL, dest, resume=False)
        return {"files": [str(dest)], "records": None, "notes": "full zip"}
    raw = http.get(URL).content
    z = zipfile.ZipFile(io.BytesIO(raw))
    name = z.namelist()[0]
    dest = out_dir / "FirmFilings.sample.csv"
    n = 0
    # The CSV has quoted newlines in some fields, so cut on raw lines but keep a generous margin.
    with z.open(name) as src, open(dest, "wb") as fh:
        for i, line in enumerate(src):
            fh.write(line)
            n = i
            if i >= limit:
                break
    return {"files": [str(dest)], "records": n, "notes": "first ~%d lines of %s (%d bytes zip)" % (n, name, len(raw))}

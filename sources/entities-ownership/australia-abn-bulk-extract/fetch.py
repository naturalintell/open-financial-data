"""Fetch australia-abn-bulk-extract: Australian Business Register (ABR) ABN Bulk Extract on data.gov.au.

Two zips (public_split_1_10.zip, public_split_11_20.zip, ~500 MB each) hold 20 XML files; every record
(one per line, an <ABR> element) is an Australian Business Number with entity type, status and dates,
legal and trading names, GST status, ASIC (ACN) number and the state/postcode of the main business address.
The CKAN API gives the current resource URLs (they are re-published weekly).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: header plus the first N <ABR> records of the first XML file, streamed from the
                remote zip by HTTP Range
  limit=None -> both zips, saved as-is (resumable)
"""

import io
from pathlib import Path

from ofd import http

API = "https://data.gov.au/data/api/3/action/package_show"


def _zips():
    pkg = http.get_json(API, params={"id": "abn-bulk-extract"})["result"]
    out = [(r["name"], r["url"]) for r in pkg["resources"] if r["url"].lower().endswith(".zip")]
    if not out:
        raise http.FetchError("no zip resources in abn-bulk-extract package")
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips = _zips()
    files = []
    if limit is None:
        for _, url in zips:
            dest = out_dir / url.rsplit("/", 1)[-1]
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
        return {"files": files, "records": None, "notes": "%d zips" % len(zips)}
    z = http.open_remote_zip(zips[0][1])
    name = z.namelist()[0]
    dest = out_dir / (name + ".sample.xml")
    n = 0
    with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
        for line in io.TextIOWrapper(src, encoding="utf-8", errors="replace"):
            if not line.strip():
                continue
            fh.write(line)
            if line.startswith("<ABR "):
                n += 1
                if n >= limit:
                    break
        fh.write("</Transfer>\n")
    return {"files": [str(dest)], "records": n, "notes": "first %d ABR records of %s" % (n, name)}

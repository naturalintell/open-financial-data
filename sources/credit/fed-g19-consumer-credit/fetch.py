"""Fetch fed-g19-consumer-credit: Federal Reserve G.19 Consumer Credit release.

Monthly outstanding revolving and non-revolving consumer credit by holder (banks, finance companies,
credit unions, federal government, nonprofit), plus terms of credit (auto loan rates, credit card
interest rates, maturities). Served by the Fed Data Download Program as one zip holding an SDMX-style
XML data file plus structure and schema files (about 6 MB of XML).

fetch(out_dir, limit=None)
  limit is ignored: the whole release is one small package and one request.
"""

import io
import zipfile
from pathlib import Path

from ofd import http

URL = "https://www.federalreserve.gov/datadownload/Output.aspx"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    r = http.get(URL, params={"rel": "G19", "filetype": "zip"})
    if not r.content.startswith(b"PK"):
        raise http.FetchError("Data Download Program did not return a zip", r.status, URL)
    dest = out_dir / "G19.zip"
    dest.write_bytes(r.content)
    files = [str(dest)]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    for name in z.namelist():
        if name.lower().endswith(".xml"):
            p = out_dir / name
            p.write_bytes(z.read(name))
            files.append(str(p))
    series = z.read("G19_data.xml").decode("utf-8", "replace").count(":Series ")
    return {"files": files, "records": series, "notes": "G.19 package, %d series" % series}

"""Fetch fed-chargeoff-delinquency-rates: Federal Reserve Charge-Off and Delinquency Rates on Loans and Leases at Commercial Banks (CHGDEL).

Quarterly seasonally adjusted and unadjusted charge-off and delinquency rates by loan category (credit cards,
consumer, residential real estate, commercial real estate, C&I, farm, leases), for all banks, the 100 largest banks
and other banks. Served as a static zip on the release page (FRB_CHGDEL_xml.zip), with the Data Download Program as fallback, as one zip holding an SDMX-style XML data file.

fetch(out_dir, limit=None)
  limit is ignored: the whole release is one small package and one request.
"""

import io
import zipfile
from pathlib import Path

from ofd import http

URL = "https://www.federalreserve.gov/releases/chargeoff/data/FRB_CHGDEL_xml.zip"
DDP = "https://www.federalreserve.gov/datadownload/Output.aspx"  # fallback; the DDP is scheduled for retirement in 2027
RELEASE = "CHGDEL"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        r = http.get(URL)
        if not r.content.startswith(b"PK"):
            raise http.FetchError("not a zip", r.status, URL)
    except http.FetchError:
        r = http.get(DDP, params={"rel": RELEASE, "filetype": "zip"})
        if not r.content.startswith(b"PK"):
            raise http.FetchError("Data Download Program did not return a zip", r.status, DDP)
    dest = out_dir / (RELEASE + ".zip")
    dest.write_bytes(r.content)
    files = [str(dest)]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    series = 0
    for name in z.namelist():
        if name.lower().endswith(".xml"):
            data = z.read(name)
            (out_dir / name).write_bytes(data)
            files.append(str(out_dir / name))
            if name.endswith("_data.xml"):
                series = data.decode("utf-8", "replace").count(":Series ")
    return {"files": files, "records": series, "notes": "%s package, %d series" % (RELEASE, series)}

"""Fetch ireland-ppr: Ireland Residential Property Price Register (Property Services Regulatory Authority).

Single zip PPR-ALL.zip (~19 MB) holding PPR-ALL.csv: every residential sale declared to Revenue since 1 Jan 2010, with date, address,
county, Eircode, price, 'not full market price' and VAT flags, property description and size band. Encoded Latin-1 (cp1252).
  limit=N    -> sample mode: first N rows read from the remote zip by HTTP Range
  limit=None -> whole zip (resumable)
"""

from pathlib import Path

from ofd import http

URL = "https://www.propertypriceregister.ie/website/npsra/ppr/npsra-ppr.nsf/downloads/PPR-ALL.zip/$FILE/PPR-ALL.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        z = http.open_remote_zip(URL)
        dest = out_dir / "PPR-ALL.sample.csv"
        n = 0
        with z.open(z.namelist()[0]) as src, open(dest, "wb") as out:
            for line in src:
                out.write(line)
                n += 1
                if n > limit:
                    break
        return {"files": [str(dest)], "records": n - 1, "notes": "first rows of PPR-ALL.csv (cp1252)"}
    dest = out_dir / "PPR-ALL.zip"
    if not dest.exists():
        http.download(URL, dest, timeout=300)
    return {"files": [str(dest)], "records": 0, "notes": "zip with PPR-ALL.csv (~113 MB)"}

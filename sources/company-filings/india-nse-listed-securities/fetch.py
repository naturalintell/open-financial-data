"""Fetch india-nse-listed-securities: NSE India static reference lists of listed securities.

Keyless static CSVs on https://nsearchives.nseindia.com/content/ :
  equities/EQUITY_L.csv        all listed equities: symbol, name, listing date, ISIN, face value
  equities/SME_EQUITY_L.csv    NSE Emerge (SME) list
  equities/DEBT.csv            listed debt securities (coupon, allotment and redemption dates)
  equities/eq_etfseclist.csv   listed ETFs with underlying
  equities/sec_list.csv        securities and price bands
  indices/ind_nifty500list.csv, ind_nifty50list.csv  index constituents with industry
Files are small (under 1 MB each) so sample and full mode fetch the same set; limit is ignored.

fetch(out_dir, limit=None) -> saves each file under out_dir, stamped by the fetch date in notes.
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://nsearchives.nseindia.com/content/"
FILES = [
    "equities/EQUITY_L.csv",
    "equities/SME_EQUITY_L.csv",
    "equities/DEBT.csv",
    "equities/eq_etfseclist.csv",
    "equities/sec_list.csv",
    "indices/ind_nifty500list.csv",
    "indices/ind_nifty50list.csv",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for f in FILES:
        dest = out_dir / f.split("/")[-1]
        http.download(BASE + f, dest, resume=False)
        text = dest.read_text(encoding="utf-8-sig", errors="replace")
        if text.lstrip().lower().startswith("<!doctype"):
            raise RuntimeError("NSE returned an HTML error page for " + f)
        rows += max(0, text.count("\n") - 1)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "snapshot %s" % dt.date.today().isoformat()}

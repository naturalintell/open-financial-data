"""Fetch occ-options-volume: Options Clearing Corporation (OCC) market data.

Three keyless pieces on marketdata.theocc.com:
  1. daily-volume-statistics: one CSV per month (Date, Equity, Index/Others, Debt, Futures, OCC Total), 2008-present.
  2. delo-download: the list of every option root symbol currently listed (txt).
  3. series-search: every listed series (expiry, strike, call/put, open interest, position limit) for one underlying.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N most recent monthly volume files, the symbol list, and series for N underlyings (max 5)
  limit=None -> every monthly file back to 2008-01, the symbol list, and series for every underlying (resumable)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import http

BASE = "https://marketdata.theocc.com"
VOL = BASE + "/daily-volume-statistics"
START = (2008, 1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "volume").mkdir(parents=True, exist_ok=True)
    (out_dir / "series").mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    today = dt.date.today()
    y, m = today.year, today.month
    n = 0
    while (y, m) >= START and (limit is None or n < limit):
        dest = out_dir / "volume" / ("%04d-%02d.csv" % (y, m))
        if not dest.exists() or (y, m) == (today.year, today.month):
            r = http.get(
                VOL,
                params={"reportType": "D", "format": "csv", "volumeQueryType": "O", "symbolType": "O", "reportDate": "%04d%02d10" % (y, m)},
            )
            if r.content.startswith(b"Report is not available"):
                m -= 1
                if m == 0:
                    y, m = y - 1, 12
                continue  # current month may not exist yet
            dest.write_bytes(r.content)
        rows += dest.read_bytes().count(b"\n") - 2
        files.append(str(dest))
        n += 1
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    # option roots currently listed
    roots_f = out_dir / "option_roots.txt"
    if not roots_f.exists():
        roots_f.write_bytes(http.get(BASE + "/delo-download", params={"prodType": "ALL", "downloadFields": "OS", "format": "txt"}).content)
    files.append(str(roots_f))
    symbols = sorted(
        {re.sub(r"^[0-9]", "", ln.split("\t")[0]).strip() for ln in roots_f.read_text(errors="replace").splitlines() if ln.strip()}
    )
    symbols = [s for s in symbols if s]
    take = symbols
    if limit is not None:
        take = [s for s in ("AAPL", "SPY", "TSLA", "SPX", "QQQ") if s in symbols][: min(limit, 5)] or symbols[: min(limit, 5)]
    got = 0
    for s in take:
        dest = out_dir / "series" / ("%s.txt" % s)
        if not dest.exists():
            # symbolType U = underlying (covers every root of that underlying, e.g. SPX incl. SPXW);
            # roots that are not an underlying symbol (SPXW, adjusted roots) fall back to symbolType O = option root.
            for st in ("U", "O"):
                r = http.get(BASE + "/series-search", params={"symbolType": st, "symbol": s})
                if b"Series/contract" in r.content:
                    dest.write_bytes(r.content)
                    break
            else:
                continue
        got += 1
        rows += dest.read_bytes().count(b"\n")
        files.append(str(dest))
    return {
        "files": files,
        "records": rows,
        "notes": "%d monthly volume files, %d option roots listed, %d underlyings with series/open interest" % (n, len(symbols), got),
    }

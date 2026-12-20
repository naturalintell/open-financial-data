"""Fetch globalx-etf-holdings: Global X ETFs daily full holdings from the publisher's keyless asset host.

The fund pages on globalxetfs.com sit behind a Vercel JavaScript checkpoint (HTTP 429), but the files those
pages link to are plain static CSVs on the asset host, one per fund per business day, with history:
  https://assets.globalxetfs.com/funds/holdings/<ticker>_full-holdings_<YYYYMMDD>.csv
Layout: line 1 fund name, line 2 "Fund Holdings Data as of MM/DD/YYYY", line 3 header
(% of Net Assets, Ticker, Name, SEDOL, Market Price ($), Shares Held, Market Value ($)), then one row per position.
The fund list page is blocked, so the ticker list below was verified by live requests; a ticker that stops
returning a file is skipped. Extend TICKERS from sec-investment-company-series-class when Global X launches funds.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the latest available business day for the first N tickers
  limit=None -> the latest business day for every ticker; set env OFD_GLOBALX_FROM=YYYY-MM-DD (about 2024-11 is the
                earliest served) to also backfill every business day from that date to the latest. Resumable:
                files that exist are skipped; days with no file (holidays, before launch) are skipped silently.
"""

import datetime as dt
import os
import re
from pathlib import Path

from ofd import config, http

URL = "https://assets.globalxetfs.com/funds/holdings/%s_full-holdings_%s.csv"
TICKERS = (
    "AIQ ALTY AQWA ARGT AUSF BKCH BOTZ BUG CATH CHIQ CLOU COPX CTEC DAX DIV DJIA DRIV EBIZ EFAS EMBD EMC "
    "FINX FLOW GNOM GOEX GREK GURU HERO HYDR LIT MILN MLPA MLPX NORW PAVE PFFD QDIV QRMI QYLD QYLG RNRG "
    "RYLD SDEM SDIV SHLD SIL SNSR SOCL SPFF SRET URA XRMI XYLD XYLG AGNG DTCR"
).split()
ASOF = re.compile(r"as of (\d{2})/(\d{2})/(\d{4})", re.I)


def _get(ticker, day):
    """Return the CSV text for one fund and day, or None when no file exists (404) or the body is not a CSV."""
    try:
        r = http.get(URL % (ticker.lower(), day.strftime("%Y%m%d")))
    except http.FetchError as e:
        if e.status == 404:
            return None
        raise
    text = r.text
    if "<html" in text[:500].lower() or "Fund Holdings Data" not in text[:300]:
        return None
    return text


def _latest_day(ticker):
    """Newest business day with a file, looking back at most 10 days from today."""
    d = dt.date.today()
    for _ in range(10):
        if d.weekday() < 5 and _get(ticker, d) is not None:
            return d
        d -= dt.timedelta(days=1)
    return None


def fetch(out_dir, limit=None):
    config.load_env()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tickers = TICKERS[: (limit if limit else len(TICKERS))]
    latest = _latest_day("QYLD")
    if latest is None:
        raise http.FetchError("no Global X holdings file found for QYLD in the last 10 days")
    days = [latest]
    start = os.environ.get("OFD_GLOBALX_FROM") if not limit else None
    if start:
        d = dt.date.fromisoformat(start)
        days = []
        while d <= latest:
            if d.weekday() < 5:
                days.append(d)
            d += dt.timedelta(days=1)
    files, rows, miss = [], 0, []
    for t in tickers:
        got = 0
        for day in days:
            dest = out_dir / ("%s_%s.csv" % (t, day.strftime("%Y%m%d")))
            if dest.exists():
                files.append(str(dest))
                got += 1
                continue
            text = _get(t, day)
            if text is None and len(days) == 1:  # single-day mode: step back a few days for funds that lag
                for back in range(1, 4):
                    d2 = day - dt.timedelta(days=back)
                    text = _get(t, d2)
                    if text is not None:
                        dest = out_dir / ("%s_%s.csv" % (t, d2.strftime("%Y%m%d")))
                        break
            if text is None:
                continue
            dest.write_text(text, encoding="utf-8")
            files.append(str(dest))
            rows += max(0, text.count("\n") - 3)
            got += 1
        if not got:
            miss.append(t)
    return {
        "files": files[:30],
        "records": rows,
        "notes": "%d tickers, %d days; no file for: %s" % (len(tickers), len(days), miss or "none"),
    }

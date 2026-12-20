"""Fetch direxion-etf-holdings: Direxion leveraged and thematic ETF daily holdings (including swap exposures).

Each ETF has a stable keyless CSV: https://www.direxion.com/holdings/<TICKER>.csv
(three header lines: fund name, ticker, shares outstanding; then TradeDate, AccountTicker, StockTicker,
SecurityDescription, Shares, Price, MarketValue, Cusip, HoldingsPercent). Leveraged funds list swap and
futures lines next to the equity holdings, which is where much leveraged-ETF exposure lives.
Direxion's own fund list page is behind a Cloudflare challenge, so the ticker list below was verified by
live requests (every ticker returned a CSV on the sample date); a ticker that disappears is skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N tickers
  limit=None -> all known tickers, today's snapshot saved under its trade date (history needs a daily run)
"""

import re
from pathlib import Path

from ofd import http

URL = "https://www.direxion.com/holdings/%s.csv"
TICKERS = (
    "SOXL SOXS TECL TECS SPXL SPXS TNA TZA LABU LABD FAS FAZ WEBL WEBS NAIL DRN DRV CURE HIBL HIBS MIDU "
    "YINN YANG JNUG JDST NUGT DUST ERX ERY TMF TMV TYD TYO UTSL DPST PILL RETL DUSL DFEN WANT MEXX KORU "
    "EURL BRZU INDL EDC EDZ CHAU AIBU AIBD"
).split()
DATE = re.compile(r'"(\d{2})/(\d{2})/(\d{4})')


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, miss = [], 0, []
    for t in TICKERS[: (limit if limit else len(TICKERS))]:
        try:
            r = http.get(URL % t)
        except http.FetchError as e:
            miss.append("%s:%s" % (t, e.status))
            continue
        text = r.text
        if '"TradeDate"' not in text:
            miss.append("%s:not-csv" % t)
            continue
        m = DATE.search(text)
        d = "%s-%s-%s" % (m.group(3), m.group(1), m.group(2)) if m else "undated"
        dest = out_dir / ("%s_%s.csv" % (t, d))
        if not dest.exists():
            dest.write_text(text, encoding="utf-8")
        files.append(str(dest))
        rows += text.count("\n") - 4
    return {"files": files[:30], "records": rows, "notes": "%d tickers tried; missing: %s" % (len(TICKERS), miss or "none")}

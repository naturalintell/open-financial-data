"""Fetch japan-mof-jgb-auction-results: Japan Ministry of Finance JGB and T-bill auction history (Excel).

Three keyless .xls workbooks on www.mof.go.jp, updated after every auction:
  Auction_Results_for_JGBs.xls     coupon-bearing JGB auctions (bond number, issue/maturity dates, offered/allotted
                                   amounts, average and lowest accepted prices and yields, bid-to-cover, tail)
  Auction_Results_for_T-bills.xls  Treasury discount bill and FB auctions
  e-ryudousei_historical_data.xls  liquidity-enhancement auctions (buy-backs of off-the-run issues)
Page: https://www.mof.go.jp/english/policy/jgbs/auction/past_auction_results/index.html
Workbooks are saved raw (BIFF .xls needs xlrd or LibreOffice later).

fetch(out_dir, limit=None)
  limit is ignored for file choice (three small files, 1.2 MB); with limit=N only the first N workbooks are fetched.
  limit=None -> all three.
"""

from pathlib import Path

from ofd import http

BASE = "https://www.mof.go.jp/english/policy/jgbs/auction/past_auction_results/"
FILES = ["Auction_Results_for_JGBs.xls", "Auction_Results_for_T-bills.xls", "e-ryudousei_historical_data.xls"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = FILES if limit is None else FILES[: max(1, limit)]
    files, total = [], 0
    for name in names:
        body = http.get(BASE + name, timeout=120).content
        if not body.startswith(b"\xd0\xcf\x11\xe0"):  # OLE2 header of a real .xls
            raise RuntimeError("%s is not an Excel workbook (got %r)" % (name, body[:40]))
        dest = out_dir / name
        dest.write_bytes(body)
        files.append(str(dest))
        total += len(body)
    return {"files": files, "records": len(files), "notes": "%d workbooks, %d bytes" % (len(files), total)}

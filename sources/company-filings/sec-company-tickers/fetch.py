"""Fetch sec-company-tickers: SEC's ticker / CIK / exchange mapping files and the full CIK-to-name lookup.

Files (all keyless, sec.gov needs a contact email via OFD_CONTACT):
  company_tickers.json            ticker -> CIK, title (operating companies and ETFs)
  company_tickers_exchange.json   same plus exchange (fields + data arrays)
  company_tickers_mf.json         mutual fund series/class ids -> tickers
  cik-lookup-data.txt             every CIK ever issued with its name, one per line (large)
  ticker.txt                      legacy ticker<TAB>cik file

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the small JSON files in full, cik-lookup-data.txt cut at N*1000 bytes
  limit=None -> all files, whole
"""

from pathlib import Path

from ofd import http

SMALL = [
    "https://www.sec.gov/files/company_tickers.json",
    "https://www.sec.gov/files/company_tickers_exchange.json",
    "https://www.sec.gov/files/company_tickers_mf.json",
    "https://www.sec.gov/include/ticker.txt",
]
BIG = "https://www.sec.gov/Archives/edgar/cik-lookup-data.txt"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for url in SMALL + [BIG]:
        dest = out_dir / url.rsplit("/", 1)[1]
        cap = None
        if url == BIG and limit is not None:
            cap = max(1, limit) * 1000
        http.download(url, dest, max_bytes=cap, resume=False)
        files.append(str(dest))
        text = dest.read_text(encoding="utf-8", errors="replace")
        if dest.suffix == ".json":
            import json

            obj = json.loads(text)
            records += len(obj.get("data") or obj) if isinstance(obj, dict) else len(obj)
        else:
            records += text.count("\n")
    return {"files": files, "records": records, "notes": "ticker maps + cik-lookup (truncated in sample mode)"}

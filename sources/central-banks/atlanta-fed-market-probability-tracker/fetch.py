"""Fetch atlanta-fed-market-probability-tracker: Atlanta Fed Market Probability Tracker (options-implied distributions).

The tracker derives risk-neutral probability distributions for average SOFR (the policy-rate proxy) from CME 3-month SOFR
option prices, daily, per contract reference window (statistics: mean, mode, quartiles, probability of cut or hike, probability
by 25 bp range). It is the open analogue of FedWatch: the market-implied probability of a hike, cut or hold before each
announcement. The DATA sheet has about 331k long-format rows from 2023-06.

Files (keyless, linked from the tracker page):
  mpt_histdata.xlsx  full daily history of the implied statistics (about 8.5 MB; sheets LICENSE, DICTIONARY, DATA)
  mpt_source.zip     source code and data pointers (9 KB)
  two methodology PDFs (estimation specifics, simplex regression)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest files (zip and PDFs); the big xlsx is truncated to 1 MB
  limit=None -> all four files in full
"""

from pathlib import Path

from ofd import http

B = "https://www.frbatlanta.org/-/media/Project/Atlanta/FRBA/Documents/research-and-data/data/market-probability-tracker/"
FILES = [
    "mpt_histdata.xlsx",
    "mpt_source.zip",
    "market-probability-tracker_estimation-specifics.pdf",
    "market-probability-tracker_simplex-regression.pdf",
]


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for f in FILES:
        dest = out / f
        cap = 1_000_000 if (limit and f.endswith(".xlsx")) else None
        if not dest.exists():
            http.download(B + f, dest, max_bytes=cap)
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %d bytes (xlsx truncated in sample mode)" % (len(files), total)}

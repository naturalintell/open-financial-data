"""Fetch lendingclub-loan-book-2007-2018: LendingClub accepted-loan book 2007 to 2018Q4 (public loan-level P2P credit data).

LendingClub published its loan book (every funded loan with grade, rate, term, borrower income, DTI, FICO band, state, purpose,
and monthly-updated status, balances and recoveries) until it left the public platform in 2020. The CSV circulates widely;
this source uses the Hugging Face dataset codesignal/lending-club-loan-accepted (CC0 label), a single 1.68 GB file with about
2.26 million loans and 151 columns. Hugging Face serves it directly with HTTP Range support and no token.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the header plus about N loans (a Range request for the first N x 1.0 KB, cut to whole lines)
  limit=None -> the whole CSV (1.68 GB), streamed to disk; skipped if the file is already complete
"""

from pathlib import Path

from ofd import http

URL = "https://huggingface.co/datasets/codesignal/lending-club-loan-accepted/resolve/main/accepted_2007_to_2018Q4.csv"
NAME = "accepted_2007_to_2018Q4.csv"
BYTES_PER_ROW = 1100


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / NAME
    if limit is None:
        total = http.content_length(URL)
        if not (dest.exists() and total and dest.stat().st_size == total):
            http.download(URL, dest, timeout=3600)
        n = sum(1 for _ in open(dest, "rb")) - 1
        return {"files": [str(dest)], "records": n, "notes": "full file, %d line records (embedded newlines possible)" % n}
    r = http.get(URL, max_bytes=max(limit * BYTES_PER_ROW, 200_000), timeout=300)
    data = r.content
    data = data[: data.rfind(b"\n") + 1]
    dest.write_bytes(data)
    n = data.count(b"\n") - 1
    return {"files": [str(dest)], "records": n, "notes": "first %d bytes, %d loans" % (len(data), n)}

"""Fetch fhfa-mirs-interest-rate-survey: FHFA Monthly Interest Rate Survey (MIRS) public use file, 1973-2019.

One row per conventional mortgage reported by lenders: loan amount, contract and effective rate, fees and points,
term, loan-to-value, purchase price, property type/purpose, fixed or adjustable, lender type, ZIP, state, CBSA and
survey cycle (YYYYMM). MIRS was discontinued in May 2019; the file is the last 46 years of that survey.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N kilobytes of the CSV (newest cycles first), cut at a line boundary,
                plus the data dictionary PDF and the historical data file
  limit=None -> the complete CSV (628 MB, resumable download), the data dictionary and the historical data file
"""

from pathlib import Path

from ofd import http

BASE = "https://www.fhfa.gov/document/d/mirs/"
CSV = BASE + "mirs-public-use-file.csv"
EXTRAS = ["mirs-data-dictionary", "mirs-historical-data-file"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    dest = out_dir / "mirs-public-use-file.csv"
    if limit is None:
        if not (dest.exists() and dest.stat().st_size > 600_000_000):
            http.download(CSV, dest, timeout=1800)
        records_note = "complete CSV"
    else:
        r = http.get(CSV, max_bytes=int(limit) * 1000)
        data = r.content
        cut = data.rfind(b"\n")
        dest.write_bytes(data[: cut + 1] if cut > 0 else data)
        records_note = "first %d bytes" % len(data)
    files.append(str(dest))
    for name in EXTRAS:
        ext = ".pdf" if "dictionary" in name else ".csv"
        d = out_dir / (name + ext)
        if not d.exists():
            http.download(BASE + name, d)
        files.append(str(d))
    rows = max(0, dest.read_bytes().count(b"\n") - 1) if limit else 0
    return {"files": files, "records": rows, "notes": records_note}

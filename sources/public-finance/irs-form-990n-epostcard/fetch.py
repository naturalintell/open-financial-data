"""Fetch irs-form-990n-epostcard: IRS Form 990-N (e-Postcard) filings by small tax-exempt organisations.

One keyless bulk file, pipe-delimited, refreshed monthly by the IRS:
  https://apps.irs.gov/pub/epostcard/data-download-epostcard.zip  (one member, data-download-epostcard.txt)
Columns (per the IRS layout page): EIN, tax year, legal name, terminated flag, gross receipts <= $50k flag,
tax-period begin, tax-period end, website, principal officer name and address, mailing address, DBA names.

  limit=N    -> sample mode: first N lines of the member, read through HTTP Range (no full download)
  limit=None -> whole zip downloaded (resumable)
"""

from pathlib import Path

from ofd import http

URL = "https://apps.irs.gov/pub/epostcard/data-download-epostcard.zip"
LAYOUT = "https://www.irs.gov/charities-non-profits/form-990-series-downloads"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "data-download-epostcard.zip"
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": 0, "notes": "full zip (%d bytes); unzip for the pipe-delimited txt" % dest.stat().st_size}
    z = http.open_remote_zip(URL)
    name = z.namelist()[0]
    dest = out_dir / "epostcard-sample.txt"
    n = 0
    with z.open(name) as fh, open(dest, "wb") as out:
        for line in fh:
            if not line.strip():
                continue
            out.write(line)
            n += 1
            if n >= limit:
                break
    return {"files": [str(dest)], "records": n, "notes": "first %d rows of %s via Range reads" % (n, name)}

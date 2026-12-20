"""Fetch sba-ppp-loans: SBA Paycheck Protection Program (PPP) loan-level FOIA data.

13 CSVs (about 5.2 GB, ~11.8M loans) at data.sba.gov/dataset/ppp-foia: borrower name and address, lender, loan amount, jobs retained, forgiveness amount, NAICS, race/gender/veteran fields.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first ~N rows of the first file, byte-range limited (files are not downloaded in full)
  limit=None -> every CSV/ZIP listed on the dataset page, saved as-is (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://data.sba.gov/dataset/ppp-foia"
LINK = re.compile(r'href="(https://data\.sba\.gov/sites/default/files/[^"]+\.(?:csv|zip))"')
BYTES_PER_ROW = 1500  # generous upper bound used to turn a row limit into a byte range


def _links():
    html = http.get_text(PAGE)
    links = sorted(set(LINK.findall(html)))
    if not links:
        raise http.FetchError("no data links found on " + PAGE)
    return links


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    files, rows = [], 0
    if limit is not None:
        links = links[:1]
    for url in links:
        dest = out_dir / url.rsplit("/", 1)[-1]
        if limit is None:
            if not dest.exists():
                http.download(url, dest, timeout=600)
            files.append(str(dest))
            continue
        if dest.suffix == ".zip":
            http.download(url, dest, max_bytes=max(limit * BYTES_PER_ROW, 200_000))
            files.append(str(dest))
            continue
        r = http.get(url, max_bytes=max(limit * BYTES_PER_ROW, 50_000))
        lines = r.content.decode("utf-8-sig", errors="replace").splitlines()
        if r.truncated:
            lines = lines[:-1]  # drop the cut-off last line
        lines = lines[: limit + 1]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rows += max(len(lines) - 1, 0)
        files.append(str(dest))
    return {"files": files[:20], "records": rows, "notes": "%d files from %s" % (len(files), PAGE)}

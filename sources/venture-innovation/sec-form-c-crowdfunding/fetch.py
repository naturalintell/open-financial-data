"""Fetch sec-form-c-crowdfunding: SEC's quarterly Crowdfunding Offerings Data Sets (Regulation Crowdfunding, Form C).

Each quarter is one zip of tab-delimited tables (FORM_C_SUBMISSION, FORM_C_ISSUER_INFORMATION,
FORM_C_COISSUER_INFORMATION, FORM_C_DISCLOSURE, FORM_C_ISSUER_JURISDICTIONS, FORM_C_ISSUER_SIGNATURE,
FORM_C_SIGNATURE), 2016 Q2 to present, about 100-600 KB each.

URL pattern (from the SEC dataset record on data.gov): the zips are served from
  https://www.sec.gov/files/dera/data/crowdfunding-offerings-data-sets/{yyyy}q{q}_cf.zip

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email in the User-Agent.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest available quarter only, first N rows of each table (HTTP Range)
  limit=None -> every quarterly zip saved as-is (about 40 files, resumable)
"""

from pathlib import Path

from ofd import http
from ofd.kit import edgar

URL = "https://www.sec.gov/files/dera/data/crowdfunding-offerings-data-sets/%dq%d_cf.zip"
FIRST = (2016, 2)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, quarters = [], 0, 0
    for y, q in edgar.quarters_newest_first(FIRST):
        url = URL % (y, q)
        dest = out_dir / ("%dq%d_cf.zip" % (y, q))
        try:
            if limit is not None:
                z = http.open_remote_zip(url)
            elif not dest.exists():
                http.download(url, dest)
        except http.FetchError as e:
            if e.status in (403, 404):  # quarter not published yet
                continue
            raise
        if limit is None:
            files.append(str(dest))
            quarters += 1
            continue
        got, count = edgar.sample_zip_tables(z, out_dir / ("%dq%d" % (y, q)), limit, (".tsv", ".txt"))
        files += got
        rows += count
        quarters += 1
        break  # sample mode: one quarter is enough
    return {"files": files[:20], "records": rows, "notes": "%d quarter(s)" % quarters}

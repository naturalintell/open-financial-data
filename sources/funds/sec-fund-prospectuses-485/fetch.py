"""Fetch sec-fund-prospectuses-485: Post-effective amendments to fund registration statements (485BPOS/485APOS): full mutual fund and ETF prospectuses and statements of additional information.

Method: EDGAR quarterly form index (full-index/YYYY/QTRn/form.idx, fixed-width) lists every filing;
rows whose form type is in FORMS are fetched as the complete submission text file
(https://www.sec.gov/Archives/edgar/data/<CIK>/<accession>.txt), which holds the main document,
exhibits and (for XML-era filings) the structured XML.

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email in the User-Agent.
SEC fair-access policy: at most 10 requests/second; the shared http helper throttles to ~6/s.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest quarter that has an index; first N matching filings
                (each capped at MAX_SAMPLE_BYTES), plus that quarter's filtered index
  limit=None -> every quarter from START: filtered index kept as idx/YYYYQn.tsv and every filing
                saved under filings/YYYYQn/ (resumable: existing files are skipped)
"""

from ofd.kit import edgar

FORMS = {"485APOS", "485BPOS", "485BXT"}
START = (1996, 1)
MAX_SAMPLE_BYTES = 1_500_000


def fetch(out_dir, limit=None):
    return edgar.fetch_submissions_by_form(out_dir, limit, START, FORMS, MAX_SAMPLE_BYTES)

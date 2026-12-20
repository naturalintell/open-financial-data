"""Fetch sec-form-144-notices: Form 144 notices of proposed sales of restricted and control securities (Rule 144), complete submission text (XML since 2023).

Method: EDGAR quarterly form index (Archives/edgar/full-index/YYYY/QTRq/form.gz, fallback form.idx) lists every
filing with its form type and path. Rows whose form type matches are kept and the complete submission text file
(Archives/edgar/data/<CIK>/<accession>.txt) is downloaded. Newest quarter first; existing files are skipped so the
run is resumable. Same pattern as the sibling source sec-form-25-delistings.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching filings of the newest quarter whose index is available,
                each cut at 400 KB (same requests and parsing as the full run, just fewer of them)
  limit=None -> every matching filing from the start quarter to the present

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email. Obey the 10 requests/second limit
(the http helper throttles to about 6 per second). NOT live-tested here because OFD_CONTACT was not set.
"""

from ofd.kit import edgar

FORMS = ("144", "144/A")
PREFIXES = ()
START = (2022, 1)
SAMPLE_BYTES = 400_000


def fetch(out_dir, limit=None):
    return edgar.fetch_submissions_by_prefix(out_dir, limit, START, prefixes=PREFIXES, forms=FORMS, sample_bytes=SAMPLE_BYTES)

"""Fetch sec-comment-letters: SEC staff comment letters (UPLOAD) and company responses (CORRESP) as complete submission text.

Method: EDGAR quarterly form index (Archives/edgar/full-index/YYYY/QTRq/form.gz, fallback form.idx) lists every
filing with its form type and path. Rows whose form type starts with one of PREFIXES are kept, and the complete
submission text file (Archives/edgar/data/<CIK>/<accession>.txt: main document plus exhibits, SGML-wrapped) is
downloaded. Newest quarter first; existing files are skipped so the run is resumable.
Staff letters appear as form type UPLOAD and company replies as CORRESP (both carry the review file number and form under review in the text).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching filings of the newest quarter whose index is available,
                each cut at 400 KB (same requests and parsing as the full run, just fewer of them)
  limit=None -> every matching filing from 2004Q1 to the present. Expect about 420,000 letters, small text files; UPLOAD staff letters are released after review closes.

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email. Obey the 10 requests/second limit
(the http helper throttles to about 6 per second).
"""

from ofd.kit import edgar

PREFIXES = ("UPLOAD", "CORRESP")
START = (2004, 1)
SAMPLE_BYTES = 400_000


def fetch(out_dir, limit=None):
    return edgar.fetch_submissions_by_prefix(out_dir, limit, START, prefixes=PREFIXES, sample_bytes=SAMPLE_BYTES)

"""Fetch sec-prospectuses-registration-statements: registration statements and prospectuses (S-1, S-3, S-4, S-8, S-11, F-1/3/4/10, SB-2, 424B1-8, FWP, POS AM) as complete submission text.

Method: EDGAR quarterly form index (Archives/edgar/full-index/YYYY/QTRq/form.gz, fallback form.idx) lists every
filing with its form type and path. Rows whose form type starts with one of PREFIXES are kept, and the complete
submission text file (Archives/edgar/data/<CIK>/<accession>.txt: main document plus exhibits, SGML-wrapped) is
downloaded. Newest quarter first; existing files are skipped so the run is resumable.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching filings of the newest quarter whose index is available,
                each cut at 400 KB (same requests and parsing as the full run, just fewer of them)
  limit=None -> every matching filing from 1993Q1 to the present. Expect about 1.7 million filings; 424B2 pricing supplements alone are 730,000.

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email. Obey the 10 requests/second limit
(the http helper throttles to about 6 per second).
"""

from ofd.kit import edgar

PREFIXES = ("424B", "S-1", "S-3", "S-4", "S-8", "S-11", "F-1", "F-3", "F-4", "F-10", "SB-2", "FWP", "POS AM")
START = (1993, 1)
SAMPLE_BYTES = 400_000


def fetch(out_dir, limit=None):
    return edgar.fetch_submissions_by_prefix(out_dir, limit, START, prefixes=PREFIXES, sample_bytes=SAMPLE_BYTES)

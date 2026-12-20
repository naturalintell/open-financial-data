"""Fetch sec-10k-annual-reports: every 10-K family annual report (10-K, 10-K405, 10-KSB, 10-KT and amendments) as complete submission text.

Method: EDGAR quarterly form index (Archives/edgar/full-index/YYYY/QTRq/form.gz, fallback form.idx) lists every
filing with its form type and path. Rows whose form type starts with one of PREFIXES are kept, and the complete
submission text file (Archives/edgar/data/<CIK>/<accession>.txt: main document plus exhibits, SGML-wrapped) is
downloaded. Newest quarter first; existing files are skipped so the run is resumable.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching filings of the newest quarter whose index is available,
                each cut at 400 KB (same requests and parsing as the full run, just fewer of them)
  limit=None -> every matching filing from 1993Q1 to the present. Expect about 354,000 filings, several hundred GB of raw submission text (exhibits, XBRL and uuencoded graphics included); one request per filing, about 16 hours at 6 requests/second. Delete a bad .txt to refetch it.

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email. Obey the 10 requests/second limit
(the http helper throttles to about 6 per second).
"""

from ofd.kit import edgar

PREFIXES = ("10-K", "10K")
START = (1993, 1)
SAMPLE_BYTES = 400_000


def fetch(out_dir, limit=None):
    return edgar.fetch_submissions_by_prefix(out_dir, limit, START, prefixes=PREFIXES, sample_bytes=SAMPLE_BYTES)

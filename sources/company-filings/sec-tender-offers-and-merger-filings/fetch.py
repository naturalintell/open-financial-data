"""Fetch sec-tender-offers-and-merger-filings: tender-offer, going-private and merger-communication filings (SC TO-T/I/C, SC 14D9, SC 13E3, SC 13E4, Rule 425) as complete submission text.

Method: EDGAR quarterly form index (Archives/edgar/full-index/YYYY/QTRq/form.gz, fallback form.idx) lists every
filing with its form type and path. Rows whose form type matches are kept and the complete submission text file
(Archives/edgar/data/<CIK>/<accession>.txt) is downloaded. Newest quarter first; existing files are skipped so the
run is resumable. Based on the sibling source sec-proxy-statements.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching filings of the newest quarter whose index is available,
                each cut at 400 KB (same requests and parsing as the full run, just fewer of them)
  limit=None -> every matching filing from the start year to the present

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email. Obey the 10 requests/second limit
(the http helper throttles to about 6 per second).
"""

from ofd.kit import edgar

FORMS = ("425", "SC13E3", "SC 13E3", "SC13E4", "SC 13E4", "SC14D1", "SC 14D1")
PREFIXES = ("SC TO", "SC14D9", "SC 14D9", "SC13E3", "SC 13E3")
START = (1994, 1)
SAMPLE_BYTES = 400_000


def fetch(out_dir, limit=None):
    return edgar.fetch_submissions_by_prefix(out_dir, limit, START, prefixes=PREFIXES, forms=FORMS, sample_bytes=SAMPLE_BYTES)

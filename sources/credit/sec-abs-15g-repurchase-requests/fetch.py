"""Fetch sec-abs-15g-repurchase-requests: SEC EDGAR Form ABS-15G asset-backed securities repurchase request reports.

Form types ABS-15G and ABS-15G/A on EDGAR. Rule 15Ga-1 reports by securitizers of every demand to repurchase or replace a loan for breach of representations and warranties, with the asset class, trustee, pool CIK, and amounts demanded, repurchased, in dispute or withdrawn; the same form carries Rule 15Ga-2 third-party due-diligence findings.

Method: EDGAR quarterly form index (https://www.sec.gov/Archives/edgar/full-index/YYYY/QTRn/form.gz, one
gzip text file per quarter listing every filing), newest quarter first, then each matching filing's complete
submission text file (https://www.sec.gov/Archives/<path from index>). The SEC requires a contact address in the
User-Agent: the shared http helper builds it from OFD_CONTACT in .env and raises NeedsSetup when it is missing.
This fetcher could therefore NOT be live-tested on the machine that built it; URL patterns and the
fixed-width index layout follow SEC documentation and the sibling fetcher sec-424b-debt-prospectuses.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N newest matching filings
  limit=None -> every matching filing from 2012 Q1 onward (resumable: existing files are skipped,
                matching index rows per quarter are cached under index/)
"""

from ofd.kit import edgar

FORMS = {"ABS-15G", "ABS-15G/A"}
START = (2012, 1)


def fetch(out_dir, limit=None):
    return edgar.fetch_form_reports(out_dir, limit, START, FORMS)

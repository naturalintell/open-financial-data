"""Fetch sec-form-10-d-abs-distribution-reports: SEC EDGAR Form 10-D asset-backed issuer distribution reports.

Form types 10-D and 10-D/A on EDGAR. Every monthly or quarterly distribution report filed by an ABS trust under Regulation AB: payment waterfall, pool balance, delinquency and loss tables, servicer and trustee statements, repurchase activity and legal-proceedings items, usually with an EX-99 servicer report.

Method: EDGAR quarterly form index (https://www.sec.gov/Archives/edgar/full-index/YYYY/QTRn/form.gz, one
gzip text file per quarter listing every filing), newest quarter first, then each matching filing's complete
submission text file (https://www.sec.gov/Archives/<path from index>). The SEC requires a contact address in the
User-Agent: the shared http helper builds it from OFD_CONTACT in .env and raises NeedsSetup when it is missing.
This fetcher could therefore NOT be live-tested on the machine that built it; URL patterns and the
fixed-width index layout follow SEC documentation and the sibling fetcher sec-424b-debt-prospectuses.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N newest matching filings
  limit=None -> every matching filing from 2006 Q1 onward (resumable: existing files are skipped,
                matching index rows per quarter are cached under index/)
"""

from ofd.kit import edgar

FORMS = {"10-D", "10-D/A"}
START = (2006, 1)


def fetch(out_dir, limit=None):
    return edgar.fetch_form_reports(out_dir, limit, START, FORMS)

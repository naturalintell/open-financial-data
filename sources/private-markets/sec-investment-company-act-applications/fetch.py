"""Fetch sec-investment-company-act-applications: Investment Company Act exemptive applications and the SEC orders that grant them (Form 40-APP and amendments, 40-OIP/40-6B notices and orders). These carry the co-investment relief that BDCs, interval funds and private-credit vehicles depend on, plus relief for non-traded funds, ETFs and managers.

Method (all documented EDGAR paths, nothing scraped from search pages):
  1. quarterly form index  https://www.sec.gov/Archives/edgar/full-index/{yyyy}/QTR{q}/form.idx
     (fixed-width: form type, company, CIK, date filed, file name) filtered to form types 40-APP, 40-APP/A, 40-OIP, 40-6B
  2. per filing folder listing  https://www.sec.gov/Archives/edgar/data/{cik}/{accession-no-dashes}/index.json
  3. every text-like document in the folder (.htm/.html/.txt/.xml; images, PDFs and zips skipped)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N matching filings of the newest quarter that has any
  limit=None -> every quarter from 1996 to today, resumable (a filing folder that already exists is skipped)

Needs OFD_CONTACT in .env (sec.gov requires a contact email in the User-Agent). Untested without it:
the URL patterns follow SEC's EDGAR access documentation.
"""

from ofd.kit import edgar

FORMS = {"40-APP", "40-APP/A", "40-OIP", "40-6B"}
START = (1996, 1)


def fetch(out_dir, limit=None):
    return edgar.fetch_filing_folders(out_dir, limit, START, FORMS)

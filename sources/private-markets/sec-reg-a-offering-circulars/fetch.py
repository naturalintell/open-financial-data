"""Fetch sec-reg-a-offering-circulars: full text of Regulation A offering statements and periodic reports: Form 1-A (Part II offering circulars), 1-A/A, 1-A POS, 253G1-4 circular supplements, QUALIF notices, annual 1-K, semiannual 1-SA and special 1-U reports.

Method (all documented EDGAR paths, nothing scraped from search pages):
  1. quarterly form index  https://www.sec.gov/Archives/edgar/full-index/{yyyy}/QTR{q}/form.idx
     (fixed-width: form type, company, CIK, date filed, file name) filtered to form types 1-A, 1-A/A, 1-A POS, 1-K, 1-K/A, 1-SA, 1-U, 253G1, 253G2, 253G3, 253G4
  2. per filing folder listing  https://www.sec.gov/Archives/edgar/data/{cik}/{accession-no-dashes}/index.json
  3. every text-like document in the folder (.htm/.html/.txt/.xml; images, PDFs and zips skipped)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N matching filings of the newest quarter that has any
  limit=None -> every quarter from 2015 Q2 (Reg A+ in force) to today, resumable (a filing folder that already exists is skipped)

Needs OFD_CONTACT in .env (sec.gov requires a contact email in the User-Agent). Untested without it:
the URL patterns follow SEC's EDGAR access documentation.
"""

from ofd.kit import edgar

FORMS = {"1-A", "1-A/A", "1-A POS", "1-K", "1-K/A", "1-SA", "1-U", "253G1", "253G2", "253G3", "253G4"}
START = (2015, 2)


def fetch(out_dir, limit=None):
    return edgar.fetch_filing_folders(out_dir, limit, START, FORMS)

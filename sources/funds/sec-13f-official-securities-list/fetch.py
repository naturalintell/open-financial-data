"""Fetch sec-13f-official-securities-list: SEC Official List of Section 13(f) Securities.

Quarterly list of securities eligible for Form 13F reporting (CUSIP, issuer, class, status), TXT from about 2008 and PDF back to 1996.
Page: https://www.sec.gov/rules-regulations/staff-guidance/division-investment-management-frequently-asked-questions/official-list-section-13f-securities
Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email (the http helper adds it to the User-Agent
and raises NeedsSetup when it is missing). Not run live on the machine that wrote it (no OFD_CONTACT), so the file links
are read from the SEC page at run time instead of being guessed: the page links include irregular names and directories.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N file links on the page (newest first), same listing and download code as the full run
  limit=None -> every selected file link on the page (resumable: existing files are skipped)
"""

from ofd.kit import edgar

PAGE = "https://www.sec.gov/rules-regulations/staff-guidance/division-investment-management-frequently-asked-questions/official-list-section-13f-securities"


def select(urls):
    # TXT files first (parseable), then PDFs; each newest first as listed on the page.
    lists = [u for u in urls if "13flist" in u.rsplit("/", 1)[-1]]
    return [u for u in lists if u.lower().endswith(".txt")] + [u for u in lists if u.lower().endswith(".pdf")]


def fetch(out_dir, limit=None):
    return edgar.fetch_page_files(out_dir, limit, PAGE, select)

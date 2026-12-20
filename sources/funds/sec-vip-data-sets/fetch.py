"""Fetch sec-vip-data-sets: SEC Variable Insurance Product (VIP) Data Sets.

Monthly (current year) and annual (2023-2025) zips extracted from N-3, N-4 and N-6 XBRL filings.
Page: https://www.sec.gov/data-research/sec-markets-data/variable-insurance-product-data-sets
Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email (the http helper adds it to the User-Agent
and raises NeedsSetup when it is missing). Not run live on the machine that wrote it (no OFD_CONTACT), so the file links
are read from the SEC page at run time instead of being guessed: the page links include irregular names and directories.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N file links on the page (newest first), same listing and download code as the full run
  limit=None -> every selected file link on the page (resumable: existing files are skipped)
"""

from ofd.kit import edgar

PAGE = "https://www.sec.gov/data-research/sec-markets-data/variable-insurance-product-data-sets"


def select(urls):
    return [u for u in urls if u.lower().endswith(".zip") and "vip" in u.rsplit("/", 1)[-1].lower()]


def fetch(out_dir, limit=None):
    return edgar.fetch_page_files(out_dir, limit, PAGE, select)

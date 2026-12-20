"""Fetch sec-money-market-fund-information: SEC Money Market Fund Information.

Monthly list of money market funds that filed Form N-MFP (CIK, series id, fund and class names), January 2013 onward. CSV only; the XML twin is skipped.
Page: https://www.sec.gov/data-research/sec-markets-data/money-market-fund-information
Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email (the http helper adds it to the User-Agent
and raises NeedsSetup when it is missing). Not run live on the machine that wrote it (no OFD_CONTACT), so the file links
are read from the SEC page at run time instead of being guessed: the page links include irregular names and directories.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N file links on the page (newest first), same listing and download code as the full run
  limit=None -> every selected file link on the page (resumable: existing files are skipped)
"""

from ofd.kit import edgar

PAGE = "https://www.sec.gov/data-research/sec-markets-data/money-market-fund-information"


def select(urls):
    # Monthly CSVs (some sit under /files/node/ or /files/data/ paths); skip the data dictionary.
    return [u for u in urls if u.lower().endswith(".csv") and "mmf" in u.rsplit("/", 1)[-1].lower()]


def fetch(out_dir, limit=None):
    return edgar.fetch_page_files(out_dir, limit, PAGE, select)

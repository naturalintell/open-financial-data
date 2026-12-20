"""Fetch sec-closed-end-fund-information: SEC Closed-End Fund Information.

Annual list of registered closed-end funds (811 file number, CIK, name, address, last filing), 2012-present.
Page: https://www.sec.gov/data-research/sec-markets-data/closed-end-fund-information
Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email (the http helper adds it to the User-Agent
and raises NeedsSetup when it is missing). Not run live on the machine that wrote it (no OFD_CONTACT), so the file links
are read from the SEC page at run time instead of being guessed: the page links include irregular names and directories.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N file links on the page (newest first), same listing and download code as the full run
  limit=None -> every selected file link on the page (resumable: existing files are skipped)
"""

import re

from ofd.kit import edgar

PAGE = "https://www.sec.gov/data-research/sec-markets-data/closed-end-fund-information"


def select(urls):
    # All yearly CSVs, plus the XML for any year that has no CSV (2021).
    lists = [u for u in urls if re.search(r"closed[-_]end", u.rsplit("/", 1)[-1])]
    csv = [u for u in lists if u.lower().endswith(".csv")]
    years = {re.search(r"(20\d\d)", u.rsplit("/", 1)[-1]).group(1) for u in csv if re.search(r"(20\d\d)", u.rsplit("/", 1)[-1])}
    extra = []
    for u in lists:
        m = re.search(r"(20\d\d)", u.rsplit("/", 1)[-1])
        if u.lower().endswith(".xml") and m and m.group(1) not in years:
            extra.append(u)
    return csv + extra


def fetch(out_dir, limit=None):
    return edgar.fetch_page_files(out_dir, limit, PAGE, select)

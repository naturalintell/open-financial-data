"""Fetch sec-im-adviser-statistics: harvest and download the files linked on one SEC page.

PAGE lists the files; every link matching PATTERN is downloaded (skipping files already on disk).
Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email in the User-Agent
(the http helper adds it; this script never contains an address). Without it the test reports needs_setup.

fetch(out_dir, limit=None)
  limit=N    -> first N matching links (newest first as listed on the page)
  limit=None -> every matching file
"""

import re

from ofd.kit import edgar

PAGE = "https://www.sec.gov/data-research/investment-management-data/division-investment-management-investment-adviser-statistics"
PATTERN = re.compile(r'(?:href=["\'])(/files/investment/[^"\']*adviser-statistics[^"\']*\.(?:pdf|xlsx))', re.I)


def fetch(out_dir, limit=None):
    return edgar.fetch_linked_files(out_dir, limit, PAGE, PATTERN)

"""Fetch apra-adi-statistics: APRA Quarterly authorised deposit-taking institution (ADI) statistics.

Australian Prudential Regulation Authority publishes Excel workbooks for every Australian bank, building
society and credit union: quarterly performance since September 2004 (balance sheet, income, asset quality,
capital), the ADI centralised publication since March 2013 (key statistics, capital adequacy, liquidity,
credit quality, by institution), and property exposures. The workbooks are linked from
https://www.apra.gov.au/quarterly-authorised-deposit-taking-institution-statistics

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N workbooks linked on the page
  limit=None -> every .xlsx linked on the page, saved raw (skips existing files; xlsx needs a third-party
                parser, which a later stage must supply)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.apra.gov.au"
PAGE = BASE + "/quarterly-authorised-deposit-taking-institution-statistics"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    hrefs = sorted(set(re.findall(r'href="([^"]+\.xlsx)"', html, re.I)), reverse=True)
    if limit is not None:
        hrefs = hrefs[:limit]
    files = []
    for href in hrefs:
        url = urllib.parse.urljoin(BASE + "/", href)
        name = urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name)
        dest = out_dir / name
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "records = Excel workbooks"}

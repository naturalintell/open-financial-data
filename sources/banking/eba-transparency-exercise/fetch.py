"""Fetch eba-transparency-exercise: EBA EU-wide Transparency Exercise full databases.

Every year (2013, 2015-2025) the EBA publishes bank-by-bank disclosures for ~120 large EU/EEA banks:
capital (tr_oth), credit-risk exposures by country and portfolio (tr_cre), market risk (tr_mrk),
sovereign exposures (tr_sov), plus the metadata and data dictionary workbooks. Each year has its own page
that links the CSVs.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest N CSV files, each cut at 2 MB (HTTP Range)
  limit=None -> every CSV and XLSX linked on every year page, skipping existing files
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.eba.europa.eu"
ROOT = "/risk-and-data-analysis/risk-analysis/"
PAGES = [  # (year label, path) newest first
    ("2025", ROOT + "eu-wide-transparency-exercise"),
    ("2024", ROOT + "eu-wide-transparency-exercise/2024-eu-wide-transparency-exercise"),
    ("2023", ROOT + "eu-wide-transparency-exercise/2023-eu-wide-transparency-exercise"),
    ("2022", ROOT + "eu-wide-transparency-exercise/2022-eu-wide-transparency-exercise"),
    ("2021", ROOT + "eu-wide-transparency-exercise/2021-eu-wide-transparency"),
    ("2020", ROOT + "eu-wide-transparency-exercise/2020-eu-wide-transparency"),
    ("2019", ROOT + "eu-wide-transparency-exercise/2019-eu-wide-transparency"),
    ("2018", ROOT + "2018-eu-wide-transparency-exercise"),
    ("2017", ROOT + "2017-eu-wide-transparency-exercise"),
    ("2016", ROOT + "2016-eu-wide-transparency-exercise"),
    ("2015", ROOT + "2015-eu-wide-transparency-exercise"),
    ("2013", ROOT + "2013-eu-wide-transparency-exercise"),
]
SAMPLE_BYTES = 2_000_000
# The 2024 year page only links Power BI tools, but the full database sits at the same path pattern as the other years.
EXTRA = {
    "2024": [
        BASE + "/assets/TE2024/Full_database/256109/" + f
        for f in ("tr_cre.csv", "tr_mrk.csv", "tr_sov.csv", "tr_oth.csv", "SDD.xlsx", "TR_Metadata.xlsx")
    ]
}


def _links(path):
    try:
        html = http.get_text(BASE + path)
    except http.FetchError as e:
        if e.status == 404:
            return []
        raise
    out = []
    for href in sorted(set(re.findall(r'href="([^"]+\.(?:csv|xlsx))"', html, re.I))):
        out.append(urllib.parse.urljoin(BASE + path, href.replace(" ", "%20")))
    out.sort(key=lambda u: (not u.lower().endswith(".csv"), u))  # CSVs first
    return out


def _name(url):
    return urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for year, path in PAGES:
        urls = _links(path)
        urls += [u for u in EXTRA.get(year, []) if u not in urls]
        urls.sort(key=lambda u: (not u.lower().endswith(".csv"), u))
        if limit is not None:
            urls = [u for u in urls if u.lower().endswith(".csv")]
        for url in urls:
            if limit is not None and n >= limit:
                break
            dest = out_dir / year / _name(url)
            if limit is None:
                if not dest.exists():
                    http.download(url, dest)
            else:
                http.download(url, dest, max_bytes=SAMPLE_BYTES, resume=False)
            files.append(str(dest))
            n += 1
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "records = files; sample files are truncated at %d bytes" % SAMPLE_BYTES}

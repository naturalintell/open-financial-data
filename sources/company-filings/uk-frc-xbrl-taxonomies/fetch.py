"""Fetch uk-frc-xbrl-taxonomies: FRC UK and Irish digital reporting taxonomies (FRS 101/102, UK-IFRS, UKSEF, charities, Irish Revenue).

The FRC publishes one page per annual suite listing zip downloads (/documents/<id>/<name>.zip). The fetcher reads the
'current' and 'historical' index pages, follows each year page, and saves every taxonomy zip it finds under out_dir
(FRC-<year>-Taxonomy-*.zip, Charities-*, Irish-Revenue-*, Presentation_Sheets*).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N zips found, newest suite first
  limit=None -> every zip on every suite page (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

SITE = "https://www.frc.org.uk"
ROOT = SITE + "/library/standards-codes-policy/accounting-and-reporting/frc-taxonomies/"
INDEXES = [ROOT + "current-uk-and-irish-digital-reporting-taxonomies/", ROOT + "historical-uk-and-irish-digital-reporting-taxonomies/"]
YEAR_PAGE = re.compile(
    r'href="(/library/standards-codes-policy/accounting-and-reporting/frc-taxonomies/(?:current|historical)-uk-and-irish-digital-reporting-taxonomies/(?:20\d\d)-[^"]*/)"'
)
ZIP = re.compile(r'href="(/documents/\d+/[^"]+\.zip)"')


def _suite_pages():
    pages = []
    for idx in INDEXES:
        html = http.get_text(idx)
        pages += [SITE + p for p in YEAR_PAGE.findall(html)]
    return sorted(set(pages), key=lambda p: re.search(r"/(20\d\d)-", p).group(1), reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for page in _suite_pages():
        for href in dict.fromkeys(ZIP.findall(http.get_text(page))):
            if limit is not None and len(files) >= limit:
                return {"files": files, "records": len(files), "notes": "%d zips, %d bytes downloaded" % (len(files), nbytes)}
            year = re.search(r"/(20\d\d)-", page).group(1)
            name = href.rsplit("/", 1)[1]
            dest = out_dir / year / ("%s__%s" % (href.split("/")[2], name))
            if not dest.exists():
                nbytes += http.download(SITE + href, dest)["bytes"]
            files.append(str(dest))
    return {"files": files[:20], "records": len(files), "notes": "%d zips, %d bytes downloaded" % (len(files), nbytes)}

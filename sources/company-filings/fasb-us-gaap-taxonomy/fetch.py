"""Fetch fasb-us-gaap-taxonomy: FASB US GAAP Financial Reporting Taxonomy releases (XBRL).

xbrl.fasb.org/us-gaap/<year>/us-gaap-<year>.zip holds the full taxonomy for a year: element
definitions with FASB ASC reference citations (the link from an accounting rule to the tag companies
use in 10-K/10-Q XBRL), labels, presentation/calculation/definition linkbases, and the SEC-required
disclosure modules. The element names are the keys behind sec-xbrl-company-facts.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N newest yearly releases (zip ~7 MB each) plus the file list
  limit=None -> every yearly zip that exists (2023 onward is published as one zip)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://xbrl.fasb.org/us-gaap/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    years = sorted(set(re.findall(r'href="(20\d\d)/"', http.get_text(BASE))), reverse=True)
    files = []
    got = 0
    for y in years:
        if limit and got >= limit:
            break
        zip_url = "%s%s/us-gaap-%s.zip" % (BASE, y, y)
        if http.content_length(zip_url) is None:
            continue  # older years are published as loose files, not a zip
        dest = out_dir / ("us-gaap-%s.zip" % y)
        if not dest.exists():
            http.download(zip_url, dest, timeout=600)
        lst = out_dir / ("USGAAP%sFileList.xml" % y)
        if not lst.exists():
            try:
                http.download("%s%s/USGAAP%sFileList.xml" % (BASE, y, y), lst)
            except http.FetchError:
                pass
        files += [str(dest)] + ([str(lst)] if lst.exists() else [])
        got += 1
    if not got:
        raise RuntimeError("no taxonomy zips found")
    return {"files": files, "records": got, "notes": "%d yearly taxonomy zips" % got}

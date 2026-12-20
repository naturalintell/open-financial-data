"""Fetch uk-companies-house-bulk: Companies House "Free Company Data Product".

download.companieshouse.gov.uk/en_output.html lists the monthly-ish snapshot of every live UK company
(BasicCompanyDataAsOneFile-YYYY-MM-DD.zip, ~470 MB, one CSV) and the same file split in 7 parts.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N CSV rows (plus header) streamed out of the remote zip by Range
  limit=None -> the whole snapshot zip (resumable download)
"""

import io
import re
from pathlib import Path

from ofd import http

BASE = "https://download.companieshouse.gov.uk/"
PAGE = BASE + "en_output.html"


def _one_file():
    html = http.get_text(PAGE)
    names = re.findall(r'href="(BasicCompanyDataAsOneFile-[0-9-]+\.zip)"', html)
    if not names:
        raise http.FetchError("no BasicCompanyDataAsOneFile zip listed on %s" % PAGE)
    return names[0]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = _one_file()
    if limit is None:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest)
        return {"files": [str(dest)], "records": None, "notes": "snapshot zip %s" % name}
    z = http.open_remote_zip(BASE + name)
    member = z.namelist()[0]
    dest = out_dir / (member + ".sample.csv")
    n = 0
    with z.open(member) as src, open(dest, "w", encoding="utf-8", newline="") as fh:
        for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8-sig", errors="replace")):
            fh.write(line)
            if i > 0:
                n += 1
            if n >= limit:
                break
    return {"files": [str(dest)], "records": n, "notes": "first %d rows of %s" % (n, name)}

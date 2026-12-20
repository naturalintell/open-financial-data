"""Fetch uk-charity-commission-register: Charity Commission for England and Wales register of charities (public extract).

The register download page (https://register-of-charities.charitycommission.gov.uk/en/register/full-register-download)
links 13 zipped tables, each in a JSON and a tab-delimited TXT edition, on a public Azure blob container (no key,
refreshed weekly). The TXT edition holds the same rows in 1.3 GB instead of 4.3 GB (the JSON repeats every key and null),
so this fetcher uses TXT:
  charity (register entries), charity_annual_return_history, _parta, _partb (income and expenditure by category,
  assets, employees, volunteers, trustees), charity_area_of_operation, charity_classification, charity_event_history,
  charity_governing_document, charity_other_names, charity_other_regulators, charity_policy, charity_published_report,
  charity_trustee.
The blob links are read from the download page each run (honest User-Agent, plain GET works); if the page cannot be
read the stable names below are used.

  limit=N    -> sample mode: the first N tables (financial return table first), first ~1 MB of each TXT member read
                through HTTP Range and cut at a row boundary
  limit=None -> every TXT zip downloaded whole (about 186 MB), resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://register-of-charities.charitycommission.gov.uk/en/register/full-register-download"
BASE = "https://ccewuksprdoneregsadata1.blob.core.windows.net/data/txt/publicextract."
TABLES = [
    "charity_annual_return_partb",
    "charity",
    "charity_annual_return_parta",
    "charity_annual_return_history",
    "charity_trustee",
    "charity_classification",
    "charity_area_of_operation",
    "charity_event_history",
    "charity_governing_document",
    "charity_policy",
    "charity_other_names",
    "charity_other_regulators",
    "charity_published_report",
]


def _urls():
    """Table name -> zip URL, from the download page when it is readable, else the built-in names."""
    out = {t: BASE + t + ".zip" for t in TABLES}
    try:
        html = http.get_text(PAGE)
        for m in re.finditer(r"https://[a-z0-9]+\.blob\.core\.windows\.net/[a-z]+/txt/publicextract\.([a-z_]+)\.zip", html):
            out[m.group(1)] = m.group(0)
            if m.group(1) not in TABLES:
                TABLES.append(m.group(1))  # a table added by the Commission is picked up too
    except http.FetchError:
        pass
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = _urls()
    files, records = [], 0
    if limit is None:
        for t in TABLES:
            dest = out_dir / ("publicextract.%s.zip" % t)
            if not dest.exists():
                http.download(urls[t], dest)
            files.append(str(dest))
        return {"files": files, "records": 0, "notes": "%d zips (tab-delimited TXT inside, CRLF rows)" % len(files)}
    for t in TABLES[:limit]:
        z = http.open_remote_zip(urls[t])
        name = z.namelist()[0]
        with z.open(name) as fh:
            b = fh.read(1 << 20)
        cut = b.rfind(b"\r\n")
        if cut > 0:
            b = b[: cut + 2]
        dest = out_dir / name
        dest.write_bytes(b)
        records += b.count(b"\r\n") - 1
        files.append(str(dest))
    return {"files": files, "records": records, "notes": "first 1 MB of each of %d tables, cut at a row boundary" % len(files)}

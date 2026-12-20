"""Fetch sec-edgar-reporting-taxonomies: the SEC's own XBRL taxonomies hosted at xbrl.sec.gov.

dei (cover-page data), ecd (executive compensation / pay versus performance), cyd (cybersecurity), ffd (filing fees),
spac, vip, oef, rr, cef, snj, sro (fund and SPAC disclosures), plus the reference lists country, currency, exch, naics,
sic, stpr. Each is a single schema file xbrl.sec.gov/<name>/<year>/<name>-<year>.xsd with its labels, definitions and
role types embedded; written by SEC staff, so public domain (17 U.S.C. 105).

xbrl.sec.gov answers only clients that declare a contact email: set OFD_CONTACT in .env (see manual_setup).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N existing schema files
  limit=None -> every taxonomy x year 2009..2027 that exists (404 = not published; resumable)
"""

from pathlib import Path

from ofd import http

NAMES = ["dei", "ecd", "cyd", "ffd", "spac", "vip", "oef", "rr", "cef", "snj", "sro", "country", "currency", "exch", "naics", "sic", "stpr"]
YEARS = list(range(2027, 2008, -1))
URL = "https://xbrl.sec.gov/%s/%d/%s-%d.xsd"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, nbytes = [], 0
    for name in NAMES:
        for year in YEARS:
            if limit is not None and len(files) >= limit:
                return {"files": files, "records": len(files), "notes": "%d schemas, %d bytes downloaded" % (len(files), nbytes)}
            dest = out_dir / name / ("%s-%d.xsd" % (name, year))
            if not dest.exists():
                try:
                    nbytes += http.download(URL % (name, year, name, year), dest, retries=1)["bytes"]
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
            files.append(str(dest))
    return {"files": files[:20], "records": len(files), "notes": "%d schemas, %d bytes downloaded" % (len(files), nbytes)}

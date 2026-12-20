"""Fetch nsw-property-sales-information: NSW Valuer General Property Sales Information (PSI), yearly bulk files 1990 to date.

The publisher's own hosts (www.valuergeneral.nsw.gov.au, valuation.property.nsw.gov.au) sit behind a Cloudflare managed
challenge, so scripts get HTTP 403. The Internet Archive's Wayback Machine holds a capture of every yearly file
(https://www.valuergeneral.nsw.gov.au/__psi/yearly/{YYYY}.zip, one zip of 52 weekly zips, each with the fixed-format
semicolon-delimited .DAT sales files plus a creative_commons.txt licence notice). This fetcher lists the captures through the
Wayback CDX API, takes the newest good capture of each year and downloads the raw capture ("id_" form, byte-identical to what the
publisher served at capture time).

  limit=N    -> sample mode: the N newest yearly zips (about 12-15 MB each; one is enough to see real sales)
  limit=None -> every yearly zip 1990 to date (about 36 files, about 380 MB), resumable (finished files are skipped)

The current year's zip is only as fresh as its last capture; re-run later, or fetch the weekly zips by hand, to top it up.
"""

import re
from pathlib import Path

from ofd import http
from ofd.kit import archive_org

ORIGIN = "valuergeneral.nsw.gov.au/__psi/yearly/*"
MIN_BYTES = 100_000  # captures of an error page are well under this


def _captures():
    rows = archive_org.cdx_rows(ORIGIN, "timestamp,original,length", timeout=180)
    best = {}
    for ts, original, length in rows:
        m = re.search(r"yearly/(\d{4})\.zip$", original)
        if not m or int(length) < MIN_BYTES:
            continue
        year = m.group(1)
        if year not in best or ts > best[year][0]:
            best[year] = (ts, original, int(length))
    return best


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    best = _captures()
    if not best:
        raise RuntimeError("no Wayback captures of the NSW PSI yearly files were found")
    years = sorted(best, reverse=True)
    if limit is not None:
        years = years[: max(1, limit)]
    files = []
    for year in years:
        ts, original, length = best[year]
        dest = out_dir / ("psi-yearly-%s.zip" % year)
        if not dest.exists():
            http.download(archive_org.wayback_url(ts, original), dest, timeout=600, retries=6)
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "records = yearly zips; %d years captured (%s to %s); Wayback capture, origin is Cloudflare-blocked"
        % (len(best), min(best), max(best)),
    }

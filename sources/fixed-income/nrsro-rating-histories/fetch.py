"""Fetch nrsro-rating-histories: SEC Rule 17g-7(b) credit rating history files (XBRL, ROCR taxonomy) published by NRSROs.

Every NRSRO must post the full rating-action history of its ratings (monthly XBRL instances, zipped) on
its own website. Agencies reachable with plain HTTP and no click-through are fetched here:
  JCR (Japan Credit Rating Agency)  page https://www.jcr.co.jp/en/service/company/regu/nrsro/ links the current zip
  Demotech                          https://www.demotech.com/17g-7.php answers with the current zip directly
  Egan-Jones                        https://17g7-xbrl.egan-jones.com/download-xbrl redirects to the current zip (about 13 MB)
Not fetched (see source.json notes): S&P (HTTP 403 to non-browser clients), Moody's,
Fitch, KBRA, Morningstar DBRS (JavaScript or login/agreement gates), HR Ratings, A.M. Best (bot wall).

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N agency zips (1 = JCR, 2 = JCR and Demotech, 3 adds Egan-Jones, 13 MB)
  limit=None -> every reachable agency zip; the file name carries the publication date, so reruns on later
                days add new monthly snapshots
"""

import datetime as dt
import re
import zipfile
from pathlib import Path

from ofd import http

JCR_PAGE = "https://www.jcr.co.jp/en/service/company/regu/nrsro/"
DEMOTECH = "https://www.demotech.com/17g-7.php"
EGAN_JONES = "https://17g7-xbrl.egan-jones.com/download-xbrl"


def _jcr_url():
    html = http.get_text(JCR_PAGE)
    m = re.search(r'href="(/download/[^"]+\.zip)"', html)
    if not m:
        raise http.FetchError("JCR zip link not found on %s" % JCR_PAGE, None, JCR_PAGE)
    return "https://www.jcr.co.jp" + m.group(1)


def _save(url, out_dir, prefix, name=None):
    resp = http.get(url, timeout=300)
    if resp.content[:2] != b"PK":
        raise http.FetchError("expected a zip from %s" % url, resp.status, url)
    if name is None:
        cd = resp.headers.get("content-disposition", "")
        m = re.search(r'filename="?([^";]+)', cd)
        name = m.group(1) if m else url.rsplit("/", 1)[-1]
    dest = out_dir / ("%s_%s" % (prefix, name))
    if not dest.exists():
        dest.write_bytes(resp.content)
    return dest


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [("JCR", _jcr_url), ("DEMOTECH", lambda: DEMOTECH), ("EGANJONES", lambda: EGAN_JONES)]
    if limit is not None:
        jobs = jobs[: max(1, min(limit, len(jobs)))]
    files, xml = [], 0
    for prefix, urlfn in jobs:
        name = "17g-7-%s.zip" % dt.date.today().isoformat() if prefix == "EGANJONES" else None
        dest = _save(urlfn(), out_dir, prefix, name)
        files.append(str(dest))
        with zipfile.ZipFile(dest) as z:
            xml += sum(1 for n in z.namelist() if n.lower().endswith(".xml"))
    return {
        "files": files,
        "records": xml,
        "notes": "records = XBRL rating-history instances (one per obligor or issuer) in %d zips" % len(files),
    }

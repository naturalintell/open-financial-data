"""Fetch uk-epc-register: England and Wales Energy Performance Certificates (domestic, non-domestic) and Display Energy Certificates.

Service: "Get energy performance of buildings data" (get-energy-performance-data.communities.gov.uk), the successor of
epc.opendatacommunities.org. Needs a free GOV.UK One Login; the bearer token is on the account page.
API (documented at /api-technical-documentation): base https://api.get-energy-performance-data.communities.gov.uk
  GET /api/files/domestic/csv, /non-domestic/csv, /display/csv, /non-domestic-recommendations/json, /display-recommendations/json  -> 302 to a short-lived S3 URL of a zip
  (regenerated on the 1st of each month; files are split by year inside the zip)
The Authorization header must NOT be sent to the S3 redirect target, so the redirect is read manually.
Set EPC_BEARER_TOKEN in .env.
  limit=N    -> sample mode: first N rows of the first CSV inside the domestic zip, read by HTTP Range
  limit=None -> the five zips in full (resumable)
"""

import urllib.error
import urllib.request
from pathlib import Path

from ofd import config, http

BASE = "https://api.get-energy-performance-data.communities.gov.uk/api/files/%s"
# (name, API path) per the "Downloading full data files" docs; the recommendation files are JSON zips
KINDS = [
    ("domestic-csv", "domestic/csv"),
    ("non-domestic-csv", "non-domestic/csv"),
    ("display-csv", "display/csv"),
    ("non-domestic-recommendations-json", "non-domestic-recommendations/json"),
    ("display-recommendations-json", "display-recommendations/json"),
]
SETUP = (
    "Free token: sign in or create a GOV.UK One Login at https://get-energy-performance-data.communities.gov.uk/ , "
    "open your account page, copy the bearer token and add EPC_BEARER_TOKEN=<token> to .env"
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _signed_url(path, token):
    req = urllib.request.Request(
        BASE % path, headers={"Authorization": "Bearer " + token, "Accept": "application/json", "User-Agent": http.USER_AGENT}
    )
    try:
        urllib.request.build_opener(_NoRedirect).open(req, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
            return e.headers["Location"]
        raise http.FetchError("HTTP %d from %s" % (e.code, BASE % path), e.code, BASE % path)
    raise http.FetchError("expected a redirect from %s" % (BASE % path), None, BASE % path)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    token = config.require("EPC_BEARER_TOKEN", SETUP).replace("Bearer ", "").strip()
    if limit is not None:
        z = http.open_remote_zip(_signed_url("domestic/csv", token))
        member = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        dest = out_dir / "domestic_certificates.sample.csv"
        n = 0
        with z.open(member) as src, open(dest, "wb") as out:
            for line in src:
                out.write(line)
                n += 1
                if n > limit:
                    break
        return {"files": [str(dest)], "records": n - 1, "notes": "first rows of %s" % member}
    files = []
    for name, path in KINDS:
        dest = out_dir / ("%s.zip" % name)
        if not dest.exists():
            http.download(_signed_url(path, token), dest, timeout=600, retries=6)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "unzip in a later stage"}

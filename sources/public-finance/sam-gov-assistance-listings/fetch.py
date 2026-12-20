"""Fetch sam-gov-assistance-listings: Assistance Listings (formerly CFDA), the catalogue of US federal assistance programmes.

GSA publishes the whole catalogue as one CSV on S3 (the SAM.gov data-services "data.gov" extract, refreshed regularly):
  https://s3.amazonaws.com/falextracts/Assistance%20Listings/datagov/AssistanceListings_DataGov_PUBLIC_CURRENT.csv
One row per programme: Assistance Listing number (e.g. 10.001), title, agency, objectives, types of assistance,
uses and restrictions, applicant and beneficiary eligibility, obligations by fiscal year, examples of funded
projects, authorizing legislation, and contact offices. It is the legal and descriptive layer behind every grant
in USAspending and every programme audited in the Federal Audit Clearinghouse.

  limit=N    -> sample mode: first N MB of the CSV (HTTP Range)
  limit=None -> the whole CSV
"""

from pathlib import Path

from ofd import http

URL = "https://s3.amazonaws.com/falextracts/Assistance%20Listings/datagov/AssistanceListings_DataGov_PUBLIC_CURRENT.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "AssistanceListings_DataGov_PUBLIC_CURRENT.csv"
    info = http.download(URL, dest, max_bytes=limit * 1024 * 1024 if limit else None, resume=limit is None)
    if info["truncated"]:
        b = dest.read_bytes()
        dest.write_bytes(b[: b.rfind(b'"\r\n') + 3] if b.rfind(b'"\r\n') > 0 else b[: b.rfind(b'"\n') + 2])
    rows = dest.read_bytes().count(b'"\n') or dest.read_bytes().count(b"\n")
    return {
        "files": [str(dest)],
        "records": rows,
        "notes": "%d bytes%s" % (info["bytes"], " (truncated sample)" if info["truncated"] else ""),
    }

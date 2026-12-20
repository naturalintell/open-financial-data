"""Fetch sam-gov-contract-opportunities: SAM.gov Contract Opportunities extract (data.gov file).

GSA publishes the public notice extract as one CSV on S3, refreshed daily:
  https://s3.amazonaws.com/falextracts/Contract%20Opportunities/datagov/ContractOpportunitiesFullCSV.csv
One row per notice (solicitations, special notices, award notices, sources sought) with agency,
NAICS/PSC, set-aside, place of performance, dates, award number/amount/awardee and the full
description text. The file is a single ~230 MB download, so there is nothing to paginate.

  limit=N    -> sample mode: first N MB of the CSV (HTTP Range; S3 supports it)
  limit=None -> the whole CSV (resumable via .part)
Entity registration data (SAM Entity Management extracts) needs a free SAM.gov API key and is
a separate lead; it is not fetched here.
"""

from pathlib import Path

from ofd import http

URL = "https://s3.amazonaws.com/falextracts/Contract%20Opportunities/datagov/ContractOpportunitiesFullCSV.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "ContractOpportunitiesFullCSV.csv"
    max_bytes = limit * 1024 * 1024 if limit else None
    info = http.download(URL, dest, max_bytes=max_bytes, resume=limit is None)
    if info["truncated"]:  # cut at the last complete line (rows can span lines, so this is approximate)
        data = dest.read_bytes()
        dest.write_bytes(data[: data.rfind(b'"\n') + 2])
    rows = dest.read_bytes().count(b'"\n"')
    return {
        "files": [str(dest)],
        "records": rows,
        "notes": "%d bytes%s" % (info["bytes"], " (truncated sample)" if info["truncated"] else ""),
    }

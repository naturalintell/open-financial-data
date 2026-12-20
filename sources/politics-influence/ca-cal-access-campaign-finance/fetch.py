"""Fetch ca-cal-access-campaign-finance: California Secretary of State CAL-ACCESS raw database export.

Daily export of the CAL-ACCESS system (campaign finance and lobbying disclosure): dbwebexport.zip, ~1.6 GB, holding ~100 tab-separated
tables (contributions RCPT_CD, expenditures EXPN_CD, late contributions S497_CD, loans LOAN_CD, lobbyist payments LPAY_CD,
filers FILERNAME_CD, filings FILER_FILINGS_CD ...), the CalFormat documentation PDFs and form PDFs.

  limit=N    -> sample mode: the first N MB of CalAccess/DATA/RCPT_CD.TSV (itemised contributions received), read out of the remote
                zip with HTTP Range requests (http.open_remote_zip), plus the filer-name table head, without downloading the archive
  limit=None -> download the complete dbwebexport.zip (resumable via .part files) and leave extraction to the processing stage
"""

from pathlib import Path

from ofd import http

URL = "https://campaignfinance.cdn.sos.ca.gov/dbwebexport.zip"
SAMPLE_MEMBERS = ["CalAccess/DATA/RCPT_CD.TSV", "CalAccess/DATA/FILERNAME_CD.TSV"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "dbwebexport.zip"
        http.download(URL, dest, timeout=900, retries=8)
        return {"files": [str(dest)], "records": 0, "notes": "complete export zip; unzip CalAccess/DATA/*.TSV for the tables"}
    z = http.open_remote_zip(URL)
    files, records = [], 0
    for member in SAMPLE_MEMBERS:
        dest = out_dir / (member.rsplit("/", 1)[1] + ".sample")
        budget = max(1, limit) * 1_000_000 // len(SAMPLE_MEMBERS)
        with z.open(member) as src:
            data = src.read(budget)
        cut = data.rfind(b"\n")
        data = data[: cut + 1] if cut > 0 else data
        dest.write_bytes(data)
        files.append(str(dest))
        records += data.count(b"\n") - 1
    return {"files": files, "records": records, "notes": "heads of %s read through the remote zip" % ", ".join(SAMPLE_MEMBERS)}

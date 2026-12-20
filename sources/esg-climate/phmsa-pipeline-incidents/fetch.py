"""Fetch phmsa-pipeline-incidents: PHMSA pipeline incident reports (gas distribution, gas transmission/gathering,
hazardous liquid, LNG), 1986-present, "flagged files" release.

One zip (about 26 MB) of Excel workbooks plus form-field PDFs. The landing page is behind an Akamai wall, but the
zip itself is a static file that downloads normally.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest spreadsheet/text members, read from the zip through HTTP Range requests
  limit=None -> the complete zip, saved as-is (resumable); unzip and parse the .xlsx files in a later stage
"""

from pathlib import Path

from ofd import http

URL = "https://www.phmsa.dot.gov/sites/phmsa.dot.gov/files/data_statistics/pipeline/PHMSA_Pipeline_Safety_Flagged_Incidents.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "PHMSA_Pipeline_Safety_Flagged_Incidents.zip"
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": 1, "notes": "complete zip saved; parse the .xlsx members later"}
    z = http.open_remote_zip(URL)
    infos = [i for i in z.infolist() if i.filename.lower().endswith((".xlsx", ".txt"))]
    infos.sort(key=lambda i: i.file_size)
    files = []
    for info in infos[:limit]:
        dest = out_dir / Path(info.filename).name
        with z.open(info.filename) as src:
            dest.write_bytes(src.read())
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "members of the zip read by Range request; all members: %d" % len(z.namelist())}

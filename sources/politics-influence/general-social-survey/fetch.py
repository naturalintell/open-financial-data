"""Fetch general-social-survey: NORC General Social Survey (GSS), 1972-2024 cumulative file.

The GSS asks ~75,000 US respondents (cumulative) about ~6,900 variables: confidence in institutions (banks, major
companies, the Fed-era financial sector), government spending preferences, class, income, politics, religion, trust.
Files from https://gss.norc.org/get-the-data/stata.html:
  GSS_stata.zip   cumulative data file gss7224_*.dta (Stata) + codebook PDF + release notes (~48 MB zipped, ~600 MB dta)
Also available there (not fetched): the same cumulative data as SPSS / SAS zips, and per-year files (1972_stata.zip ...).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the zip is opened through HTTP Range requests; docs (ReadMe, release notes, variable list
                and codebook) are saved in full and the first N MiB of the .dta, which holds the header, the variable
                names/labels and the first respondents
  limit=None -> the whole zip, saved as-is (resumable)
"""

from pathlib import Path

from ofd import http

URL = "https://gss.norc.org/content/dam/gss/get-the-data/documents/stata/GSS_stata.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "GSS_stata.zip"
        if not dest.exists():
            http.download(URL, dest, timeout=300)
        return {"files": [str(dest)], "records": 1, "notes": "full zip"}
    z = http.open_remote_zip(URL)
    files = []
    for info in z.infolist():
        if info.is_dir():
            continue
        dest = out_dir / Path(info.filename).name
        with z.open(info) as src:
            data = src.read(limit * 1024 * 1024 if info.filename.endswith(".dta") else info.file_size)
        dest.write_bytes(data)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "limit = MiB of the .dta read in sample mode"}

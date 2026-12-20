"""Fetch epa-echo-npdes-dmr: EPA ECHO NPDES Discharge Monitoring Reports: every monthly effluent measurement and permit limit reported by wastewater dischargers, one CSV per federal fiscal year.

Source files are zips of CSV tables served as static files from echo.epa.gov/files/echodownloads.
fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N data rows of up to 1 CSV member(s) per zip, read through
                HTTP Range requests (the zips are NOT downloaded)
  limit=None -> every zip saved as-is (resumable: finished zips are skipped)
"""

import io
from pathlib import Path

from ofd import http

BASE = "https://echo.epa.gov/files/echodownloads/"
FIRST_FY, LAST_FY = 2009, 2026
ZIPS = ["npdes_dmrs_fy%d.zip" % y for y in range(LAST_FY, FIRST_FY - 1, -1)] + ["npdes_dmrs_prefy2009.zip", "npdes_limits.zip"]
SAMPLE_MEMBERS = 1
_SAMPLE = [False]


def _zip_names():
    # sample mode: newest fiscal year + the limits table; full mode: everything
    return ZIPS if not _SAMPLE[0] else [ZIPS[0], ZIPS[-1]]


def fetch(out_dir, limit=None):
    _SAMPLE[0] = limit is not None
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name in _zip_names():
        url = BASE + name
        if limit is None:
            dest = out_dir / name
            if not dest.exists():
                http.download(url, dest, timeout=600)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        for member in z.namelist()[:SAMPLE_MEMBERS]:
            dest = out_dir / name[:-4] / Path(member).name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                    if i > limit:
                        break
                    fh.write(line)
                    rows += 1 if i else 0
            files.append(str(dest))
    return {"files": files[:30], "records": rows, "notes": "%d %s" % (len(files), "zip files" if limit is None else "sampled CSV members")}

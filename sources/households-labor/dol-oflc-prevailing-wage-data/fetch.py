"""Fetch dol-oflc-prevailing-wage-data: OFLC wage data (OEWS-based prevailing wage levels by occupation and area).

https://flag.dol.gov/wage-data/wage-data-downloads links one zip per wage year (July-June), e.g. OFLC_Wages_2026-27.zip, holding
  ALC_Export.csv   wage levels 1-4 and average by Area x SOC code for the ACWIA/ALC (H-1B, PERM, E-3) programmes
  EDC_Export.csv   the same for the education / other programmes
  Geography.csv, oes_soc_occs.csv, xwalk_plus.csv, release-notes PDFs and crosswalk workbooks
flag.dol.gov (unlike www.dol.gov) answers scripted clients.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of ALC_Export.csv and the Geography.csv header area from the newest zip (Range read)
  limit=None -> every wage-year zip linked on the page (resumable)
"""

import io
import re
from pathlib import Path

from ofd import http

PAGE = "https://flag.dol.gov/wage-data/wage-data-downloads"


def _zips():
    html = http.get_text(PAGE)
    return sorted(set(re.findall(r'href="(https://flag\.dol\.gov/sites/default/files/wages/[^"]+\.zip)"', html)), reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips = _zips()
    files, rows = [], 0
    if limit is not None:
        z = http.open_remote_zip(zips[0])
        for suffix in ("ALC_Export.csv", "Geography.csv"):
            member = [m for m in z.namelist() if m.endswith(suffix)][0]
            dest = out_dir / suffix
            with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8-sig", errors="replace")):
                    if i > limit:
                        break
                    fh.write(line)
                    rows += 1
            files.append(str(dest))
        return {"files": files, "records": rows, "notes": "%s; %d wage-year zips on the page" % (zips[0].split("/")[-1], len(zips))}
    for url in zips:
        dest = out_dir / url.split("/")[-1]
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d wage-year zips" % len(files)}

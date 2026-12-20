"""Fetch cftc-commitments-of-traders: the CFTC Commitments of Traders (COT) report archive.

The CFTC publishes every COT report variant as one zip per year (plus 2006-2016 / 1986-2016
history bundles) on its "Historical Compressed" page. This fetcher scrapes that index for
the plain-text (.txt) bundles and downloads them, newest first:
  deacot*      legacy report, futures only          deahistfo*   legacy, futures + options combined
  fut_disagg*  disaggregated, futures only          com_disagg*  disaggregated, combined
  fut_fin*     traders in financial futures (TFF)   com_fin*     TFF, combined
  dea_cit*     supplemental commodity index traders

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest zip files
  limit=None -> every txt zip on the page (about 160 files, resumable: existing files are skipped)

The same data is also served as a keyless Socrata API (publicreporting.cftc.gov/resource/<id>.json,
ids 6dca-aqww legacy-futures, jun7-fc8e disaggregated-futures, gpe5-46if TFF-futures, ...);
the zip files are used here because they are the official bulk route.
"""

import re
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://www.cftc.gov"
INDEX = BASE + "/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm"
LINK = re.compile(r'href="(/files/dea/history/([A-Za-z0-9_]+)\.zip)"')


def _year(stem):
    m = re.findall(r"(\d{4})", stem)
    return int(m[-1]) if m else 0


def list_zips():
    html = http.get_text(INDEX)
    seen = {}
    for path, stem in LINK.findall(html):
        if "_xls_" in stem or stem.startswith("dea_com_xls"):
            continue  # spreadsheet duplicates of the txt bundles
        seen[stem] = BASE + path
    # newest first; within a year keep report variants together
    return sorted(seen.items(), key=lambda kv: (-_year(kv[0]), kv[0]))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips = list_zips()
    if not zips:
        raise RuntimeError("no zip links found on %s (page layout changed?)" % INDEX)
    chosen = zips if limit is None else zips[:limit]
    files, nbytes = [], 0
    for stem, url in chosen:
        target = out_dir / stem  # one directory per bundle holding the extracted text member(s)
        done = target / ".done"
        if not done.exists():
            tmp = out_dir / (stem + ".zip.tmp")
            http.download(url, tmp)
            target.mkdir(exist_ok=True)
            with zipfile.ZipFile(tmp) as z:
                for info in z.infolist():
                    if info.is_dir():
                        continue
                    name = Path(info.filename).name
                    (target / name).write_bytes(z.read(info))
            tmp.unlink()
            done.write_text("ok")
        for f in sorted(target.iterdir()):
            if f.name != ".done":
                files.append(str(f))
                nbytes += f.stat().st_size
    return {
        "files": files,
        "records": len(files),
        "notes": "%d of %d txt zip bundles on the index page, %d bytes extracted" % (len(chosen), len(zips), nbytes),
    }

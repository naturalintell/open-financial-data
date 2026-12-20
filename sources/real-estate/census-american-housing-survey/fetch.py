"""Fetch census-american-housing-survey: American Housing Survey public use files (HUD-sponsored, Census-collected), 2015-latest.

Directory listings under www2.census.gov/programs-surveys/ahs/<year>/ hold, per wave, National and Metropolitan PUF zips
(household, person, mortgage, project tables as CSV). For every wave from 2015 the highest-version non-flat 'CSV.zip' of each of
National and Metropolitan is used, plus the value-label package. (Flat, SAS and older-version zips duplicate the same data.)
  limit=N    -> sample mode: first N rows of the first CSV member of the newest National zip, read via HTTP Range
  limit=None -> every selected zip (resumable)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

ROOT = "https://www2.census.gov/programs-surveys/ahs/"
FIRST_YEAR = 2015


def waves():
    years = sorted({int(y) for y in re.findall(r'href="(\d{4})/"', http.get_text(ROOT)) if int(y) >= FIRST_YEAR}, reverse=True)
    picked = []
    for y in years:
        names = [urllib.parse.unquote(n) for n in re.findall(r'href="([^"]+\.zip)"', http.get_text("%s%d/" % (ROOT, y)))]
        best = {}
        for n in names:
            m = re.match(r"AHS \d{4} (National|Metropolitan) PUF v(\d+)\.(\d+) CSV\.zip$", n)
            if m:
                key = m.group(1)
                ver = (int(m.group(2)), int(m.group(3)))
                if key not in best or ver > best[key][0]:
                    best[key] = (ver, n)
        for key in ("National", "Metropolitan"):
            if key in best:
                picked.append("%d/%s" % (y, urllib.parse.quote(best[key][1])))
        for n in names:
            if "Value Labels Package" in n:
                picked.append("%d/%s" % (y, urllib.parse.quote(n)))
    return picked


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    picked = waves()
    files = []
    if limit is not None:
        url = ROOT + next(p for p in picked if "National" in p)
        z = http.open_remote_zip(url)
        member = "household.csv" if "household.csv" in z.namelist() else z.namelist()[0]
        dest = out_dir / "ahs_national_household.sample.csv"
        n = 0
        with z.open(member) as src, open(dest, "wb") as out:
            for line in src:
                out.write(line)
                n += 1
                if n > limit:
                    break
        return {"files": [str(dest)], "records": n - 1, "notes": "first rows of %s in %s" % (member, url)}
    for p in picked:
        dest = out_dir / urllib.parse.unquote(p).replace("/", "__")
        if not dest.exists():
            http.download(ROOT + p, dest, timeout=300, retries=5)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d zips" % len(files)}

"""Fetch mexico-inegi-enoe-microdata: INEGI Encuesta Nacional de Ocupacion y Empleo (ENOE) quarterly microdata, Mexico.

https://www.inegi.org.mx/contenidos/programas/enoe/15ymas/microdatos/ has one CSV zip per quarter under three naming eras:
  {yyyy}trim{q}_csv.zip             2005 Q1 - 2020 Q1 (old ENOE)
  enoe_n_{yyyy}_trim{q}_csv.zip     2020 Q3 - 2022 Q4 (ENOE-N, telephone / new design)
  enoe_{yyyy}_trim{q}_csv.zip       2023 Q1 - present
Each zip holds CSV tables per quarter: COE1 and COE2 (questionnaire parts: employment, income), SDEM (sociodemographic), HOG (household), VIV (dwelling).
There is no index page the script can read, so candidates are probed with a 2-byte Range request and kept when a zip answers.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the SDEM and COE1 CSVs of the newest quarter found (Range read inside the remote zip)
  limit=None -> every quarterly zip found 2005..current year (resumable)
"""

import datetime as dt
import io
from pathlib import Path

from ofd import http

B = "https://www.inegi.org.mx/contenidos/programas/enoe/15ymas/microdatos/"
FIRST_YEAR = 2005


def _candidates(year, q):
    return ["%dtrim%d_csv.zip" % (year, q), "enoe_n_%d_trim%d_csv.zip" % (year, q), "enoe_%d_trim%d_csv.zip" % (year, q)]


def _size_if_zip(name):
    try:
        r = http.request(B + name, max_bytes=2, retries=1)
    except http.FetchError:
        return None
    cr = r.headers.get("content-range", "")
    if "zip" in r.headers.get("content-type", "") and "/" in cr:
        return int(cr.rsplit("/", 1)[1])
    return None


def _quarters_newest_first():
    out = []
    for y in range(dt.date.today().year, FIRST_YEAR - 1, -1):
        for q in (4, 3, 2, 1):
            for name in _candidates(y, q):
                if _size_if_zip(name):
                    out.append(name)
                    break
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        name = None
        for y in range(dt.date.today().year, FIRST_YEAR - 1, -1):
            for q in (4, 3, 2, 1):
                for cand in _candidates(y, q):
                    if _size_if_zip(cand):
                        name = cand
                        break
                if name:
                    break
            if name:
                break
        z = http.open_remote_zip(B + name)
        for tag in ("SDEM", "COE1"):
            member = [m for m in z.namelist() if tag in m.upper() and m.lower().endswith(".csv")][0]
            dest = out_dir / Path(member).name
            with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8-sig", errors="replace")):
                    if i > limit:
                        break
                    fh.write(line)
                    rows += 1
            files.append(str(dest))
        return {"files": files, "records": rows, "notes": "quarter file %s" % name}
    names = _quarters_newest_first()
    for name in names:
        dest = out_dir / name
        if not dest.exists():
            http.download(B + name, dest)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d quarterly zips" % len(names)}

"""Fetch uk-psc-register: Companies House "People with Significant Control" snapshot.

download.companieshouse.gov.uk/en_pscdata.html lists the day's snapshot: one 2.7 GB zip, or the
same data split in 33 smaller parts (psc-snapshot-YYYY-MM-DD_NofM.zip). Each part holds one
JSON-lines text file; every line is a PSC statement (individual, corporate entity, legal person,
super-secure or "no PSC" statement) keyed by company_number.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N JSON lines of part 1, streamed out of the remote zip by
                HTTP Range requests
  limit=None -> every part zip (resumable; skips parts already on disk)
"""

import io
import re
from pathlib import Path

from ofd import http

BASE = "https://download.companieshouse.gov.uk/"
PAGE = BASE + "en_pscdata.html"


def _parts():
    html = http.get_text(PAGE)
    parts = re.findall(r'href="(psc-snapshot-[0-9-]+_\d+of\d+\.zip)"', html)
    if not parts:
        raise http.FetchError("no snapshot parts listed on %s" % PAGE)
    return sorted(set(parts), key=lambda s: int(re.search(r"_(\d+)of", s).group(1)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    parts = _parts()
    files = []
    if limit is None:
        for p in parts:
            dest = out_dir / p
            if not dest.exists():
                http.download(BASE + p, dest)
            files.append(str(dest))
        return {"files": files[:20], "records": None, "notes": "%d part zips" % len(parts)}
    z = http.open_remote_zip(BASE + parts[0])
    name = z.namelist()[0]
    dest = out_dir / (name + ".sample.jsonl")
    n = 0
    with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
        for line in io.TextIOWrapper(src, encoding="utf-8", errors="replace"):
            fh.write(line)
            n += 1
            if n >= limit:
                break
    return {"files": [str(dest)], "records": n, "notes": "first %d statements of %s (of %d parts)" % (n, parts[0], len(parts))}

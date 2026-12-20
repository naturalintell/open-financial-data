"""Fetch census-lehd-qwi: LEHD Quarterly Workforce Indicators (QWI), county-level bulk CSVs.

https://lehd.ces.census.gov/data/qwi/latest_release/{st}/qwi_{st}_{dem}_{firm}_{geo}_{ind}_{own}_u.csv.gz
  st    2-letter state (plus 'us' for national)
  dem   sa (sex x age) | se (sex x education) | rh (race x ethnicity)
  firm  f (all firms) | fa (firm age) | fs (firm size)
  geo   gc county | gm metro | gs state | gw workforce area | gn national
  ind   ns sector | n3 | n4 | n5 | n6 NAICS levels
  own   op private | oslp all ownerships
Each row is a county x industry x demographic cut x quarter with 45 measures (employment, hires, separations, turnover,
earnings, job flows) and status flags. gm / gs / gw are aggregations of counties, so the default scope is GEOS = gc + gn.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows of one Rhode Island county file, read from the first ~4 MB of the gzip
                (Range request), plus the state manifest text file
  limit=None -> every state's files for GEOS (about 360 GB compressed; resumable: existing files are skipped)
"""

import re
import zlib
from pathlib import Path

from ofd import http

BASE = "https://lehd.ces.census.gov/data/qwi/latest_release/"
GEOS = ("gc", "gn")  # add gm, gs, gw for the derived metro / state / workforce-area aggregations (~2.6x more data)
FILE_RE = re.compile(r"^qwi_[a-z]{2}_(sa|se|rh)_(f|fa|fs)_(g[cmsnw])_(ns|n3|n4|n5|n6)_(op|oslp)_u\.csv\.gz$")


def _names(url):
    return re.findall(r'<a href="([^"?/][^"]*/?)"', http.get_text(url))


def _states():
    return [n.rstrip("/") for n in _names(BASE) if re.fullmatch(r"[a-z]{2}/", n)]


def _files(st):
    out = []
    for n in _names("%s%s/" % (BASE, st)):
        m = FILE_RE.match(n)
        if m and m.group(3) in GEOS:
            out.append(n)
    return sorted(out)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        name = "qwi_ri_sa_f_gc_ns_oslp_u.csv.gz"
        raw = http.get(BASE + "ri/" + name, max_bytes=4_000_000).content
        text = zlib.decompressobj(31).decompress(raw).decode("utf-8", errors="replace")
        lines = text.split("\n")[: limit + 1]
        dest = out_dir / name[:-3]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rows = len(lines) - 1
        files.append(str(dest))
        man = out_dir / "qwipu_ri_manifest.txt"
        http.download(BASE + "ri/qwipu_ri_manifest.txt", man)
        files.append(str(man))
        return {
            "files": files,
            "records": rows,
            "notes": "RI sample; %d states/areas, %d RI files in scope" % (len(_states()), len(_files("ri"))),
        }
    n = 0
    for st in _states():
        for name in _files(st):
            dest = out_dir / st / name
            if not dest.exists():
                http.download(BASE + "%s/%s" % (st, name), dest)
            files.append(str(dest))
            n += 1
        for extra in ("qwipu_%s_manifest.txt" % st, "version_qwi.txt"):
            dest = out_dir / st / extra
            if not dest.exists():
                try:
                    http.download(BASE + "%s/%s" % (st, extra), dest)
                except http.FetchError:
                    pass
    return {"files": files[:20], "records": 0, "notes": "%d files" % n}

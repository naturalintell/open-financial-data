"""Fetch census-lehd-j2j: LEHD Job-to-Job Flows (J2J), bulk CSVs by origin/destination area.

https://lehd.ces.census.gov/data/j2j/latest_release/{area}/{product}/{product}_{area}_{dem}_{firm}_{geo}_{ind}_{own}_u.csv.gz
  area     2-letter state, 'us', or 'metro' (the CBSA-level folder)
  product  j2j    flows by destination (hires, separations, job-to-job transitions, earnings of movers)
           j2jod  origin x destination flows
           j2jr   flows by residence-based demographics
  dem      sa | se | rh | d (all workers) ; firm f | fa | fs ; geo gs state | gm metro | gw ; ind n | ns ; own oslp
`*_all.csv.gz` are consolidated aggregation bundles of the same measures and `*_aggregations_u.xlsx` are documentation, so both are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of one Rhode Island j2j cut file (Range read of the gzip head) plus its manifest text
  limit=None -> every area and product, cut files only (about 205 GB compressed; resumable)
"""

import re
import zlib
from pathlib import Path

from ofd import http

BASE = "https://lehd.ces.census.gov/data/j2j/latest_release/"
PRODUCTS = ("j2j", "j2jod", "j2jr")
CUT_RE = re.compile(r"^j2j\w*_[a-z]+_[a-z]+_f\w?_g\w_n\w?_oslp_u\.csv\.gz$|^j2j\w*_[a-z]+_[a-z]+_f\w?_g\w_n\w?_\w+_u\.csv\.gz$")


def _names(url):
    return re.findall(r'<a href="([^"?/][^"]*/?)"', http.get_text(url))


def _areas():
    return [n.rstrip("/") for n in _names(BASE) if re.fullmatch(r"[a-z]{2,5}/", n)]


def _cut_files(area, product):
    try:
        names = _names("%s%s/%s/" % (BASE, area, product))
    except http.FetchError:
        return []
    return sorted(n for n in names if n.endswith("_u.csv.gz") and not n.endswith("_all.csv.gz"))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        names = _cut_files("ri", "j2j")
        name = [n for n in names if n.endswith("_ns_oslp_u.csv.gz")][0]
        raw = http.get("%sri/j2j/%s" % (BASE, name), max_bytes=1_500_000).content
        text = zlib.decompressobj(31).decompress(raw).decode("utf-8", errors="replace")
        lines = text.split("\n")[: limit + 1]
        dest = out_dir / name[:-3]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rows = len(lines) - 1
        files.append(str(dest))
        man = out_dir / "j2j_ri_manifest.txt"
        http.download("%sri/j2j/j2j_ri_manifest.txt" % BASE, man)
        files.append(str(man))
        return {"files": files, "records": rows, "notes": "RI sample; %d cut files for RI j2j; %d areas" % (len(names), len(_areas()))}
    n = 0
    for area in _areas():
        for product in PRODUCTS:
            for name in _cut_files(area, product):
                dest = out_dir / area / product / name
                if not dest.exists():
                    http.download("%s%s/%s/%s" % (BASE, area, product, name), dest)
                files.append(str(dest))
                n += 1
    return {"files": files[:20], "records": 0, "notes": "%d files" % n}

"""Fetch stb-public-use-waybill-sample: STB Carload Waybill Sample, public use files 1996-present.

One zip per year at https://www.stb.gov/wp-content/uploads/PublicUseWaybillSample<YEAR>.zip holding a
fixed-width .txt (about 2 million sampled railroad waybills a year) plus layout docs (PUB*.docx, BEA maps).
The yearly file names carry suffixes for revised years (2014-Revised, 2015..2018-REV-1-13-23), so the
links are scraped from the landing page rather than guessed.

fetch(out_dir, limit=None)
  limit=N    -> sample: read ~N waybill lines from the newest year via HTTP Range (no full download)
  limit=None -> every yearly zip, newest first, resumable (existing zips are skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.stb.gov/reports-data/waybill/"


def _links():
    html = http.get_text(PAGE)
    urls = re.findall(r'href="([^"]*PublicUseWaybillSample[^"]*\.zip)"', html)
    out = {}
    for u in urls:
        if u.startswith("/"):
            u = "https://www.stb.gov" + u
        m = re.search(r"Sample(\d{4})", u)
        if m:
            out[int(m.group(1))] = u
    if not out:
        raise http.FetchError("no waybill zip links found on %s" % PAGE, None, PAGE)
    return dict(sorted(out.items(), reverse=True))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    if limit:
        year, url = next(iter(links.items()))
        z = http.open_remote_zip(url)
        txt = [n for n in z.namelist() if n.lower().endswith(".txt")][0]
        with z.open(txt) as fh:
            raw = fh.read(limit * 260)
        raw = raw[: raw.rfind(b"\n") + 1]
        dest = out_dir / ("waybill_%d_head.txt" % year)
        dest.write_bytes(raw)
        # layout documentation lives in the same zip
        files = [str(dest)]
        for n in z.namelist():
            if n.lower().endswith(".docx"):
                p = out_dir / n
                p.write_bytes(z.read(n))
                files.append(str(p))
        return {
            "files": files,
            "records": raw.count(b"\n"),
            "notes": "year %d, first %d bytes of %s (fixed-width), plus layout docx" % (year, len(raw), txt),
        }
    files, n = [], 0
    for year, url in links.items():
        dest = out_dir / ("PublicUseWaybillSample%d.zip" % year)
        if not dest.exists():
            http.download(url, dest, timeout=600)
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": 0, "notes": "%d yearly zips downloaded (raw); unzip and parse fixed-width per layout docx" % n}

"""Fetch nhc-hurdat2-hurricane-tracks: NOAA NHC HURDAT2 best tracks (Atlantic 1851-, NE/N Central Pacific 1949-).

The NHC data directory https://www.nhc.noaa.gov/data/hurdat/ holds dated releases such as
hurdat2-1851-2025-092326.txt (Atlantic) and hurdat2-nepac-1949-2025-092926.txt (Pacific). The fetcher lists the
directory and takes the most recent release of each basin, so it keeps working when the date suffix changes.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first ~N lines of each basin file (byte range of the same files)
  limit=None -> both full files (about 6 MB in total)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.nhc.noaa.gov/data/hurdat/"
PATTERNS = {"atlantic": r"^hurdat2-1851-(\d{4})-(\d{6,8})\.txt$", "nepacific": r"^hurdat2-nepac-1949-(\d{4})-(\d{6,8})\.txt$"}


def _stamp(m):
    d = m.group(2)
    if len(d) == 8:  # MMDDYYYY
        mm, dd, yy = d[:2], d[2:4], d[4:]
    else:  # MMDDYY
        mm, dd, yy = d[:2], d[2:4], "20" + d[4:]
    return (int(m.group(1)), yy, mm, dd)


def latest_files():
    html = http.get_text(BASE)
    out = {}
    for basin, pat in PATTERNS.items():
        best = None
        for name in set(re.findall(r'href="([^"]+\.txt)"', html)):
            m = re.match(pat, name)
            if m and (best is None or _stamp(m) > best[0]):
                best = (_stamp(m), name)
        if best:
            out[basin] = best[1]
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, lines, notes = [], 0, []
    for basin, name in latest_files().items():
        dest = out_dir / ("hurdat2_%s.txt" % basin)
        if limit is None:
            if not dest.exists():
                http.download(BASE + name, dest)
        else:
            http.download(BASE + name, dest, max_bytes=limit * 60 + 2048, resume=False)
            data = dest.read_bytes()
            dest.write_bytes(data[: data.rfind(b"\n") + 1])
        n = dest.read_bytes().count(b"\n")
        lines += n
        files.append(str(dest))
        notes.append("%s <- %s (%d lines)" % (dest.name, name, n))
    return {"files": files, "records": lines, "notes": "; ".join(notes)}

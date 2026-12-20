"""Fetch census-foreign-trade: US Census Bureau merchandise trade microdata by HS10 commodity, country and customs district.

Keyless bulk route (the Census Data API at api.census.gov/data/timeseries/intltrade now rejects keyless calls, so it is
not used here): one zip per month, linked from https://www.census.gov/foreign-trade/data/IMDB.html (imports) and the
matching exports page.
  https://www.census.gov/trade/downloads/<YYYY>/Merch/im_m/IMDB<YY><MM>.ZIP   imports, member IMP_DETL.txt
  https://www.census.gov/trade/downloads/<YYYY>/Merch/ex_m/EXDB<YY><MM>.ZIP   exports, member EXP_DETL.txt
The detail member is fixed-width text, one row per HS10 commodity x country x district(s) x rate provision with that
month's value, quantity, shipping weight, duty, freight and insurance (columns *_MO) plus the year-to-date columns
(*_YR). Each monthly zip repeats year-to-date rows (zero in-month rows keep their YTD figures), so it has to be read
for every month to get every month's values. The zips also contain Windows installer junk (dotnet setup exes, dbf and cdx
copies of the same tables); only the detail member, the code tables and the layout files are read, through HTTP Range
requests on the remote zip, and the detail member is stored gzip-compressed (lossless; ~18x smaller).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of IMP_DETL and EXP_DETL of the newest published month, plus the code tables
                and layout files (the same code as the full run, with a row cap)
  limit=None -> every month from 2010-01 to the newest published (both flows), resumable (existing .gz files skipped)
"""

import datetime as dt
import gzip
from pathlib import Path

from ofd import http

BASE = "https://www.census.gov/trade/downloads/%d/Merch/%s/%s%02d%02d.ZIP"
FLOWS = {"imports": ("im_m", "IMDB", "IMP_DETL.TXT"), "exports": ("ex_m", "EXDB", "EXP_DETL.TXT")}
REF_TABLES = ("COUNTRY.TXT", "DISTRICT.TXT", "HSDESC.TXT", "ENDUSE.TXT", "NAICS.TXT", "SITC.TXT", "HITECH.TXT", "CONCORD.TXT")
FIRST = (2010, 1)


def _url(flow, y, m):
    folder, prefix, _ = FLOWS[flow]
    return BASE % (y, folder, prefix, y % 100, m)


def _months_back():
    today = dt.date.today()
    y, m = today.year, today.month
    while (y, m) >= FIRST:
        yield y, m
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def _exists(url):
    try:
        return http.content_length(url) is not None
    except http.FetchError as e:
        if e.status in (403, 404):
            return False
        raise


def _find(z, name_upper):
    for n in z.namelist():
        if n.upper() == name_upper:
            return n
    return None


def _copy_rows(z, member, dest, max_rows):
    """Copy member's lines into a gzip file; stop after max_rows (None = all). Returns the row count."""
    tmp = dest.with_name(dest.name + ".part")
    rows = 0
    with z.open(member) as src, gzip.open(tmp, "wb", compresslevel=4) as out:
        for line in src:
            out.write(line)
            rows += 1
            if max_rows is not None and rows >= max_rows:
                break
    tmp.replace(dest)
    return rows


def _save_small(z, out_dir, year, names):
    saved = []
    for want in names:
        member = _find(z, want)
        if member:
            dest = out_dir / "ref" / str(year) / want.lower()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(member))
            saved.append(str(dest))
    return saved


def _save_layouts(z, out_dir, flow):
    saved = []
    for n in z.namelist():
        up = n.upper()
        if up.startswith("DOCUMENTATION/") and up.endswith((".STR", ".LAY")) and "DETL" in up:
            dest = out_dir / "layout" / ("%s_%s" % (flow, n.rsplit("/", 1)[-1]))
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(n))
            saved.append(str(dest))
    return saved


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    ref_years, layout_done = set(), set()
    for flow in FLOWS:
        newest_found = False
        for y, m in _months_back():
            if limit is not None and newest_found:
                break
            url = _url(flow, y, m)
            dest = out_dir / "data" / ("%s_%04d%02d.txt.gz" % (flow, y, m))
            if limit is None and dest.exists():
                files.append(str(dest))
                ref_years.add(y)
                continue
            if not _exists(url):
                continue  # not published (month not out yet, or a gap in the archive)
            newest_found = True
            z = http.open_remote_zip(url)
            member = _find(z, FLOWS[flow][2])
            if not member:
                notes.append("%s %04d-%02d: no %s member" % (flow, y, m, FLOWS[flow][2]))
                continue
            records += _copy_rows(z, member, dest, limit)
            files.append(str(dest))
            if flow not in layout_done:
                files += _save_layouts(z, out_dir, flow)
                layout_done.add(flow)
            if y not in ref_years:  # code tables once per year, from the newest month of that year
                files += _save_small(z, out_dir, y, REF_TABLES)
                ref_years.add(y)
            notes.append("%s %04d-%02d" % (flow, y, m))
    return {"files": files[:60], "records": records, "notes": "; ".join(notes[:6]) + (" ..." if len(notes) > 6 else "")}

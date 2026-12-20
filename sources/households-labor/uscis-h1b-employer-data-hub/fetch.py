"""Fetch uscis-h1b-employer-data-hub: USCIS H-1B Employer Data Hub files (petition approvals and denials by employer, FY2009-present).

https://www.uscis.gov/sites/default/files/document/data/h1b_datahubexport-{year}.csv (UTF-16 little-endian csv; converted to UTF-8 on save).
Columns: fiscal year, employer, initial/continuing approvals and denials, NAICS, tax id (last four digits), state, city, ZIP.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N rows of the newest year's file
  limit=None -> every year listed on the Data Hub files page, resumable
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub/h-1b-employer-data-hub-files"
ROOT = "https://www.uscis.gov"


def _urls():
    html = http.get_text(PAGE)
    return sorted(set(ROOT + u for u in re.findall(r"(/sites/default/files/document/data/h1b_datahubexport-\d{4}\.csv)", html)))


def _decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-16-le", errors="strict") if raw[1:2] == b"\x00" else raw.decode("utf-8-sig", errors="replace")
    except UnicodeDecodeError:
        return raw.decode("utf-8-sig", errors="replace")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = _urls()
    if not urls:
        raise RuntimeError("no h1b_datahubexport links found on %s" % PAGE)
    files, rows = [], 0
    for url in urls[-1:] if limit is not None else urls:
        dest = out_dir / url.rsplit("/", 1)[1]
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        raw = http.get(url, max_bytes=(max(5000, limit * 400) * 2) if limit is not None else None).content
        text = _decode(raw).replace("\r\n", "\n")
        lines = text.split("\n")
        if limit is not None:
            lines = lines[: limit + 1]
        dest.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
        rows += len(lines) - 1
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d yearly files on the page; converted UTF-16 -> UTF-8" % len(urls)}

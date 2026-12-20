"""Fetch congressional-record: the daily Congressional Record (CREC), govinfo, 1994 to present.

Discovery: govinfo's keyless sitemaps (https://www.govinfo.gov/sitemap/CREC_sitemap_index.xml -> one sitemap per
year -> one /app/details/CREC-YYYY-MM-DD entry per issue day). Each issue is a zip
https://www.govinfo.gov/content/pkg/CREC-YYYY-MM-DD.zip holding ~30-60 MB of PDFs plus the text we want:
html/*.htm (one file per article/speech section), mods.xml (metadata: speakers, bills, page ranges) and dip.xml.
The zip is opened with HTTP Range requests and only the .htm/.xml members are read, so the PDFs are never downloaded.

Output: <out_dir>/CREC-YYYY-MM-DD/{mods.xml,dip.xml,html/*.htm}

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest issue days
  limit=None -> every issue day 1994..current, newest first (resumable: finished days are skipped)
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/CREC_sitemap_index.xml"
PKG = "https://www.govinfo.gov/content/pkg/%s.zip"


def _days_newest_first():
    years = re.findall(r"<loc>(.*?)</loc>", http.get_text(INDEX))
    for sm in sorted(years, reverse=True):
        days = re.findall(r"/details/(CREC-\d{4}-\d{2}-\d{2})</loc>", http.get_text(sm))
        for d in sorted(set(days), reverse=True):
            yield d


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n_days, n_parts = [], 0, 0
    for day in _days_newest_first():
        if limit is not None and n_days >= limit:
            break
        dest = out_dir / day
        if (dest / ".done").exists():
            n_days += 1
            continue
        z = http.open_remote_zip(PKG % day)
        for info in z.infolist():
            name = info.filename
            if not name.endswith((".htm", ".xml")):
                continue
            target = out_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(info))
            n_parts += 1
            if len(files) < 20:
                files.append(str(target))
        (dest / ".done").write_text("ok")
        n_days += 1
    return {"files": files, "records": n_parts, "notes": "%d issue days, %d text/xml parts" % (n_days, n_parts)}

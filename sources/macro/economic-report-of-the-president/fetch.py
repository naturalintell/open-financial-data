"""Fetch economic-report-of-the-president: the annual Economic Report of the President (with the CEA annual report), GovInfo ERP collection.

Years are read from https://www.govinfo.gov/sitemap/ERP_sitemap_index.xml (one sitemap per publication year); each package's
full-volume PDF is https://www.govinfo.gov/content/pkg/ERP-<year>/pdf/ERP-<year>.pdf. GovInfo answers 200 + HTML when no PDF
exists for a year, so the content type is checked. Text extraction from the PDFs is a later stage (no PDF parser in stdlib).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent volumes
  limit=None -> every volume with a PDF, resumable
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/ERP_sitemap_index.xml"
PDF = "https://www.govinfo.gov/content/pkg/ERP-%d/pdf/ERP-%d.pdf"


def years():
    xml = http.get_text(INDEX)
    return sorted({int(y) for y in re.findall(r"ERP_(\d{4})_sitemap\.xml", xml)}, reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for y in years():
        if limit is not None and len(files) >= limit:
            break
        url = PDF % (y, y)
        dest = out_dir / ("ERP-%d.pdf" % y)
        if not dest.exists():
            if "pdf" not in http.head(url).get("content-type", "").lower():
                continue
            http.download(url, dest)
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d volumes, %.1f MB" % (len(files), total / 1e6)}

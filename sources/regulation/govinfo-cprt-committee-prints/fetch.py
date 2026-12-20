"""Fetch govinfo-cprt-committee-prints: US congressional committee prints (GovInfo collection CPRT), 1968-present.

Discovery uses the public GovInfo sitemaps (no API key):
  /sitemap/CPRT_sitemap_index.xml -> /sitemap/CPRT_{year}_sitemap.xml -> package ids (CPRT-116SPRT34495)
Content: the HTML text rendering (/content/pkg/{package}/html/{package}.htm). Only about 14 percent of prints
have one; the rest are PDFs of scanned pages (mean 55 MB each, about 7,000 prints), which are recorded as
.nohtml marker files and not downloaded: OCR them or fetch /pdf/{package}.pdf in a later stage.
GovInfo answers a missing rendering with its generic error page and HTTP 200, so the first bytes are checked.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N prints spread over the newest year sitemaps (prints without HTML are skipped)
  limit=None -> every print in every year (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/CPRT_sitemap_index.xml"
HTML = "https://www.govinfo.gov/content/pkg/%s/html/%s.htm"


def _years():
    out = []
    for u in re.findall(r"<loc>([^<]+)</loc>", http.get_text(INDEX)):
        m = re.search(r"CPRT_(\d{4})_sitemap", u)
        if m:
            out.append((int(m.group(1)), u))
    return sorted(out, reverse=True)


def _is_report_html(path):
    with open(path, "rb") as fh:
        head = fh.read(600)
    return b"<title>" in head and not head.lstrip().startswith(b"<!DOCTYPE")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, count, skipped = [], 0, 0
    for year, url in _years():
        ids = sorted(set(re.findall(r"/app/details/(CPRT-[A-Za-z0-9\-]+)", http.get_text(url))))
        if limit:
            ids = ids[: max(1, limit // 3)]
        for pid in ids:
            base = out_dir / str(year) / pid
            htm = base.with_suffix(".htm")
            if not htm.exists() and not base.with_suffix(".nohtml").exists():
                base.parent.mkdir(parents=True, exist_ok=True)
                got = False
                try:
                    http.download(HTML % (pid, pid), htm, retries=2)
                    got = _is_report_html(htm)
                except http.FetchError as e:
                    if e.status != 404:
                        raise
                if not got:
                    # no text rendering: the PDF is a scan of tens of MB, so record the id instead of fetching it
                    if htm.exists():
                        htm.unlink()
                    base.with_suffix(".nohtml").write_text(pid + "\n")
                    skipped += 1
                    continue
            files.append(str(htm))
            count += 1
            if limit and count >= limit:
                return {"files": files[:20], "records": count, "notes": "sample of %d prints" % count}
    return {
        "files": files[:20],
        "records": count,
        "notes": "%d prints with HTML text, %d without (ids recorded as .nohtml; PDFs are scans, not fetched)" % (count, skipped),
    }

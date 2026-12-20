"""Fetch fed-oig-reports: Federal Reserve Board and CFPB Office of Inspector General reports, 2007-present.

oig.federalreserve.gov/reports/allyearsboardcfpb.htm lists every audit and evaluation (about 475 report pages): material
loss reviews and failed-bank supervisory reviews of state member banks (Silicon Valley Bank, Heartland Tri-State Bank,
First Georgia Community Bank, Orion Bank, ...), reviews of Board supervision programmes (consolidated supervision, banking
applications, confidential supervisory information, stress testing), information-security audits and CFPB reviews.
Each report page links a full-report PDF and usually a summary PDF (/reports/<slug>.pdf, <slug>-summary-<mon><year>.pdf).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N report pages in listing order (newest first), HTML + PDFs
  limit=None -> every report page and PDF (resumable)
"""

import re
from pathlib import Path
from urllib.parse import quote, urljoin

from ofd import http

BASE = "https://oig.federalreserve.gov"
LIST = BASE + "/reports/allyearsboardcfpb.htm"
SKIP = re.compile(
    r"/reports/(\d{4}(board|cfpb)|allyears|audit-reports|ongoing-work|semiannual-report|major-management|open-recommendations|peer-reviews)",
    re.I,
)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(exist_ok=True)
    listing = http.get_text(LIST)
    (out_dir / "pages" / "allyearsboardcfpb.htm").write_text(listing, encoding="utf-8")
    pages = []
    for h in re.findall(r'href="(/reports/[^"#]+\.htm)"', listing):
        if h not in pages and not SKIP.search(h):
            pages.append(h)
    files, n, n_pdf = [str(out_dir / "pages" / "allyearsboardcfpb.htm")], 0, 0
    for h in pages:
        if limit is not None and n >= limit:
            break
        try:
            html = http.get_text(BASE + quote(h, safe="/%"))
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        pp = out_dir / "pages" / Path(h).name
        pp.write_text(html, encoding="utf-8")
        files.append(str(pp))
        n += 1
        for p in re.findall(r'href="([^"]+\.pdf)"', html, re.I):
            u = quote(urljoin(BASE + quote(h, safe="/%"), p), safe=":/%")
            if "/reports/" not in u:
                continue
            dest = out_dir / "pdf" / u.rsplit("/", 1)[-1]
            if not dest.exists():
                try:
                    http.download(u, dest, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            files.append(str(dest))
            n_pdf += 1
    return {"files": files, "records": n, "notes": "%d report pages listed, %d fetched, %d PDFs" % (len(pages), n, n_pdf)}

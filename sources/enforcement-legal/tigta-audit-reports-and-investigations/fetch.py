"""Fetch tigta-audit-reports-and-investigations: Treasury Inspector General for Tax Administration reports and investigations.

Discovery: https://www.tigta.gov/sitemap.xml lists
  /reports/{audit,inspection-evaluation,semiannual-report,top-management-challenges,other,review}/<slug>/   (about 1,180 report pages, each with a PDF)
  /articles/investigations/<slug>/                                                                         (about 356 case write-ups: tax-fraud, IRS impersonation, employee misconduct convictions)
  /articles/congressional-hearings-and-testimonies/<slug>/ and press releases
Content:   report pages (HTML with report number/date) plus the report PDF (/sites/default/files/100/<number>.pdf); investigation pages as HTML.

fetch(out_dir, limit=None)
  limit=N    -> the first N sitemap pages of type report/article (sitemap order), PDFs included for reports
  limit=None -> every report page with PDF, every investigation / testimony / press page (resumable)
"""

import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.tigta.gov/sitemap.xml"
PDF = re.compile(r"""href=["']?(/sites/default/files/[^\s>"']+\.pdf)""", re.I)


def pages():
    urls = re.findall(r"<loc>([^<]+)</loc>", http.get_text(SITEMAP))
    keep = [
        u
        for u in urls
        if re.search(
            r"tigta\.gov/(reports/[a-z-]+/[^/]+|articles/(investigations|congressional-hearings-and-testimonies|press-releases)/[^/]+)/?$",
            u,
        )
    ]
    # reports first (most valuable), then articles
    return sorted(keep, key=lambda u: ("/reports/" not in u, u))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    todo = pages()
    if limit is not None:
        todo = todo[:limit]
    files, n = [], 0
    for u in todo:
        kind, slug = u.rstrip("/").split("/")[-2:]
        folder = out_dir / ("pages/" + kind)
        dest = folder / (slug + ".html")
        if dest.exists():
            html = dest.read_text(encoding="utf-8", errors="replace")
        else:
            try:
                html = http.get_text(u)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            a, b = html.find("<main"), html.rfind("</main>")
            main = html[a : b + 7] if a != -1 and b != -1 else html
            folder.mkdir(parents=True, exist_ok=True)
            dest.write_text("<!-- url: %s -->\n%s" % (u, main), encoding="utf-8")
            html = main
        files.append(str(dest))
        for href in set(PDF.findall(html)):
            pdf = out_dir / "pdf" / href.rsplit("/", 1)[-1]
            if not pdf.exists():
                try:
                    http.download("https://www.tigta.gov" + href, pdf, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            files.append(str(pdf))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d pages (reports, investigations, testimony)" % n}

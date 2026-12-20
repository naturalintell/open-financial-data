"""Fetch irs-taxpayer-advocate-reports: National Taxpayer Advocate annual reports, Purple Books, objectives reports and research studies.

Discovery: https://www.taxpayeradvocate.irs.gov/sitemap.xml -> pages under /reports/ (about 270: one page per report or section,
for example /reports/2024-annual-report-to-congress/full-report/).
Content:   the section HTML (main) and every PDF linked from those pages under /wp-content/uploads/ (full report, executive summary,
Purple Book of legislative recommendations, research volumes, most-litigated-issues).

fetch(out_dir, limit=None)
  limit=N    -> the first N report pages (URL order, newest annual reports last: sorted newest first) with their PDFs
  limit=None -> all report pages and PDFs (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.taxpayeradvocate.irs.gov"
PDF = re.compile(r"""href=["']?([^\s>"']*\.pdf)""", re.I)


def report_pages():
    urls = [
        u
        for u in re.findall(r"<loc>([^<]+)</loc>", http.get_text(BASE + "/sitemap.xml"))
        if "/reports/" in u and not u.endswith("/reports/")
    ]
    return sorted(urls, reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    todo = report_pages()
    if limit is not None:
        todo = todo[:limit]
    files, n = [], 0
    for u in todo:
        slug = u.split("/reports/", 1)[1].strip("/").replace("/", "__") or "index"
        dest = out_dir / "pages" / (slug + ".html")
        if dest.exists():
            html = dest.read_text(encoding="utf-8", errors="replace")
        else:
            try:
                html = http.get_text(u)
            except http.FetchError as e:
                if e.status in (403, 404):  # sitemap entry that no longer resolves
                    continue
                raise
            a, b = html.find("<main"), html.rfind("</main>")
            main = html[a : b + 7] if a != -1 and b != -1 else html
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("<!-- url: %s -->\n%s" % (u, main), encoding="utf-8")
        files.append(str(dest))
        for href in sorted(set(PDF.findall(html))):
            url = href if href.startswith("http") else BASE + href
            if "taxpayeradvocate.irs.gov" not in url:
                continue
            pdf = out_dir / "pdf" / url.split("/wp-content/uploads/", 1)[-1].replace("/", "_")
            if not pdf.exists():
                try:
                    http.download(url, pdf, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            files.append(str(pdf))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d report pages" % n}

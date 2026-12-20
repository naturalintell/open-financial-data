"""Fetch gao-reports: GAO reports and testimonies, 1989-2008 full text from GovInfo plus the live GAO RSS feed.

GAO's own site (www.gao.gov) answers automated clients with 403 (Akamai), so product pages and PDFs after 2008 cannot be
fetched politely. GovInfo's GAOREPORTS collection holds the full text of 1989-2008 and is open:

  https://www.govinfo.gov/sitemap/GAOREPORTS_sitemap_index.xml        -> one sitemap per year
  https://www.govinfo.gov/sitemap/GAOREPORTS_{year}_sitemap.xml       -> .../app/details/{packageId}
  https://www.govinfo.gov/content/pkg/{packageId}/html/{packageId}.htm   full text (plain text in <pre>)
  https://www.govinfo.gov/metadata/pkg/{packageId}/mods.xml           title, date, GAO number, subjects
  https://www.gao.gov/rss/reports.xml                                 latest reports with the GAO summary ("What GAO Found")

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the RSS feed plus the N newest GovInfo packages (2008 first)
  limit=None -> RSS feed plus every GovInfo package 1989-2008 (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/GAOREPORTS_sitemap_index.xml"
HTML = "https://www.govinfo.gov/content/pkg/%s/html/%s.htm"
MODS = "https://www.govinfo.gov/metadata/pkg/%s/mods.xml"
RSS = "https://www.gao.gov/rss/reports.xml"


def _packages(limit):
    years = sorted(set(re.findall(r"GAOREPORTS_(\d{4})_sitemap\.xml", http.get_text(INDEX))), reverse=True)
    n = 0
    for y in years:
        body = http.get_text("https://www.govinfo.gov/sitemap/GAOREPORTS_%s_sitemap.xml" % y)
        for pid in re.findall(r"/app/details/(GAOREPORTS-[^<\s]+)", body):
            yield y, pid
            n += 1
            if limit is not None and n >= limit:
                return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rss = out_dir / "gao-rss-reports.xml"
    rss.write_bytes(http.get(RSS).content)  # latest items only; descriptions hold GAO's own summaries
    files, n, nbytes = [str(rss)], 0, 0
    for year, pid in _packages(limit):
        html = out_dir / year / (pid + ".htm")
        mods = out_dir / year / (pid + ".mods.xml")
        try:
            if not html.exists():
                http.download(HTML % (pid, pid), html)
            if not mods.exists():
                http.download(MODS % pid, mods)
        except http.FetchError as e:
            if e.status == 404:  # package without an HTML rendition (PDF only)
                continue
            raise
        n += 1
        nbytes += html.stat().st_size
        if len(files) < 20:
            files.append(str(html))
    return {"files": files, "records": n, "notes": "%d GovInfo packages (%.1f MB text) + RSS feed" % (n, nbytes / 1e6)}

"""Fetch irs-internal-revenue-manual: the IRS Internal Revenue Manual (IRM), the IRS's own operating rules.

Discovery: the IRS Drupal sitemap (https://www.irs.gov/sitemap.xml?page=1..N) lists every /irm/partNN/irm_NN-NNN-NNN page
(1,771 section pages, each holding a section with its sub-sections inline).
Content:   each page's <main> HTML is saved (navigation and footer stripped).

fetch(out_dir, limit=None)
  limit=N    -> the first N IRM section pages in URL order
  limit=None -> every IRM page (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.irs.gov/sitemap.xml"
LOC = re.compile(r"<loc>([^<]+)</loc>")
IRM = re.compile(r"^https://www\.irs\.gov/irm/part\d+/[^/]+$")


def irm_urls():
    idx = http.get_text(SITEMAP)
    pages = [u.replace("&amp;", "&") for u in LOC.findall(idx)]
    urls = []
    for p in pages:
        if "sitemap.xml?page=" not in p:
            continue
        urls += [u for u in LOC.findall(http.get_text(p)) if IRM.match(u)]
    return sorted(set(urls))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "irm").mkdir(parents=True, exist_ok=True)
    urls = irm_urls()
    (out_dir / "irm_urls.txt").write_text("\n".join(urls) + "\n", encoding="utf-8")
    todo = urls if limit is None else urls[:limit]
    files, n = [], 0
    for u in todo:
        dest = out_dir / "irm" / (u.rsplit("/", 1)[-1] + ".html")
        if not dest.exists():
            try:
                html = http.get_text(u, timeout=90)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            a, b = html.find("<main"), html.rfind("</main>")
            main = html[a : b + 7] if a != -1 and b != -1 else html
            title = re.search(r"<title>(.*?)</title>", html, re.S)
            dest.write_text("<!-- url: %s | title: %s -->\n%s" % (u, (title.group(1).strip() if title else ""), main), encoding="utf-8")
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d IRM section pages of %d in the sitemap" % (n, len(urls))}

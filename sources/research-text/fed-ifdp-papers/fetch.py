"""Fetch fed-ifdp-papers: Federal Reserve Board International Finance Discussion Papers (IFDP), 1971 to present.

all-years.htm links one page per year (/econres/ifdp/<YYYY>.htm); each year page links one abstract page per
paper (/econres/ifdp/<slug>.htm); each abstract page links its PDF at /econres/ifdp/files/ifdp<NNNN>.pdf.
Saved: abstract pages under html/<year>/ and PDFs under pdf/<year>/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N papers of the newest year(s)
  limit=None -> every paper 1971 to now, resumable (existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

HOST = "https://www.federalreserve.gov"
SKIP = {"index", "all-years"}


def years():
    html = http.get_text(HOST + "/econres/ifdp/all-years.htm")
    return sorted(set(re.findall(r'href="/econres/ifdp/(\d{4})\.htm"', html)), reverse=True)


def papers(year):
    html = http.get_text("%s/econres/ifdp/%s.htm" % (HOST, year))
    slugs = []
    for slug in re.findall(r'href="/econres/ifdp/([a-z0-9-]+)\.htm"', html):
        if slug not in SKIP and not slug.isdigit() and slug not in slugs:
            slugs.append(slug)
    return slugs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total, nopdf = [], 0, 0
    for year in years():
        for slug in papers(year):
            if limit is not None and len(files) >= limit:
                break
            page = out_dir / "html" / year / (slug + ".htm")
            if page.exists():
                html = page.read_text(encoding="utf-8", errors="replace")
            else:
                html = http.get_text("%s/econres/ifdp/%s.htm" % (HOST, slug))
                page.parent.mkdir(parents=True, exist_ok=True)
                page.write_text(html, encoding="utf-8")
            m = re.search(r'href="(?:https://www\.federalreserve\.gov)?(/econres/ifdp/files/ifdp\d+[a-z0-9]*\.pdf)"', html)
            if not m:
                nopdf += 1
                continue
            dest = out_dir / "pdf" / year / Path(m.group(1)).name
            if not dest.exists():
                http.download(HOST + m.group(1), dest)
            files.append(str(dest))
            total += dest.stat().st_size
        if limit is not None and len(files) >= limit:
            break
    return {
        "files": files[:60],
        "records": len(files),
        "notes": "%.1f MB of PDFs; %d abstract pages without a PDF link" % (total / 1e6, nopdf),
    }

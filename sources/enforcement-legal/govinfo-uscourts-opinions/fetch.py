"""Fetch govinfo-uscourts-opinions: US court opinions published on GovInfo (USCOURTS collection).

GovInfo publishes a sitemap per court and year (about 3,700 of them, listed in one sitemap index). Each entry is a
package id such as USCOURTS-ca10-00-06235; the opinion is served only as PDF (the .../html/ and .../text/ URLs return a 200 "page not found" shell, checked
2026-12):
  https://www.govinfo.gov/content/pkg/<package>/pdf/<package>-0.pdf      (further documents: -1, -2, ...)
  https://www.govinfo.gov/metadata/pkg/<package>/mods.xml                 (court, case number, parties, dates)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N packages, newest court-year sitemaps first (mods.xml + first PDF each)
  limit=None -> every package in every sitemap, all documents (-0, -1, ...). Resumable: existing files are skipped.
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/USCOURTS_sitemap_index.xml"
PDF = "https://www.govinfo.gov/content/pkg/%s/pdf/%s-%d.pdf"
MODS = "https://www.govinfo.gov/metadata/pkg/%s/mods.xml"
MAX_DOCS = 25


def _sitemaps():
    locs = re.findall(r"<loc>([^<]+)</loc>", http.get_text(INDEX))

    def key(u):
        m = re.search(r"USCOURTS_([a-z0-9]+)_(\d{4})_sitemap", u)
        return (-int(m.group(2)), m.group(1)) if m else (0, u)

    return sorted(locs, key=key)


def _packages(sitemap_url):
    return re.findall(r"/app/details/(USCOURTS-[A-Za-z0-9_.-]+)", http.get_text(sitemap_url))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, pkgs, docs = [], 0, 0
    for sm in _sitemaps():
        court_year = re.search(r"USCOURTS_([a-z0-9]+)_(\d{4})_sitemap", sm)
        sub = out_dir / court_year.group(2) / court_year.group(1)
        for pkg in _packages(sm):
            if limit is not None and pkgs >= limit:
                return {"files": files[:20], "records": docs, "notes": "%d packages, %d documents" % (pkgs, docs)}
            mods = sub / ("%s.mods.xml" % pkg)
            if not mods.exists():
                http.download(MODS % pkg, mods, retries=2)
            files.append(str(mods))
            n_docs = 1 if limit is not None else MAX_DOCS
            for i in range(n_docs):
                dest = sub / ("%s-%d.pdf" % (pkg, i))
                if not dest.exists():
                    try:
                        http.download(PDF % (pkg, pkg, i), dest, retries=2)
                    except http.FetchError as e:
                        if e.status == 404:
                            break  # no further documents in this package
                        raise
                files.append(str(dest))
                docs += 1
            pkgs += 1
    return {"files": files[:20], "records": docs, "notes": "%d packages, %d documents" % (pkgs, docs)}

"""Fetch oenb-publications-archive: Oesterreichische Nationalbank (OeNB) publication series.

OeNB publishes a ~6,500-URL XML sitemap. This fetcher keeps the publication-series pages (Working Papers, Financial Stability Report, Monetary Policy & the Economy, Focus on European Economic Integration, Konjunktur aktuell, Policy Briefs, Occasional Papers, Fiscal Council reports, annual reports) in German and English; every page links the PDF issues.

fetch(out_dir, limit=None)
  limit=N    -> N pages/files spread evenly across the whole URL list (so a sample spans all years and sections)
  limit=None -> every selected URL; resumable (existing files are skipped)
Output: pages/<slug>.html (landing page), pdf/<slug>_<n>.pdf (linked PDFs), index.jsonl (url, lastmod, files).
"""

import re

from ofd.kit import sitemap

SITEMAPS = ["https://www.oenb.at/sitemap.xml"]
INCLUDE = re.compile("/daten-und-forschung/publikationen/publikationsreihen/")
EXCLUDE = re.compile("")
DIRECT_FILES = False  # True: sitemap entries are the files themselves (PDF etc.), no landing pages
MAX_PDFS = 8  # linked PDFs kept per landing page
EXTRA_DELAY = 0  # seconds slept after every request, on top of the shared throttle (robots.txt crawl-delay)


def fetch(out_dir, limit=None):
    return sitemap.fetch_archive(
        out_dir, limit, SITEMAPS, INCLUDE, EXCLUDE, direct_files=DIRECT_FILES, max_pdfs=MAX_PDFS, extra_delay=EXTRA_DELAY
    )

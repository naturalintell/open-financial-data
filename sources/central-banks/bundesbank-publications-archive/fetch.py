"""Fetch bundesbank-publications-archive: Deutsche Bundesbank reports, research papers and speeches (German and English).

Bundesbank publishes two XML sitemap indexes (German and English sites, ~50,000 URLs). This fetcher keeps the prose sections: Monatsberichte / Monthly Reports 1948-present (whole-issue PDFs), Geschaeftsberichte (annual reports), Finanzstabilitaetsberichte, studies, Discussion Papers, Research Briefs and Technical Papers, and speeches. It drops press releases (mostly Bundeswertpapiere auction notices and ECB re-posts), glossary, statistical tables and the publications/search aggregation pages (which re-list pieces of the Monthly Report issues). Each landing page links the PDF(s).

fetch(out_dir, limit=None)
  limit=N    -> N pages/files spread evenly across the whole URL list (so a sample spans all years and sections)
  limit=None -> every selected URL; resumable (existing files are skipped)
Output: pages/<slug>.html (landing page), pdf/<slug>_<n>.pdf (linked PDFs), index.jsonl (url, lastmod, files).
"""

import re

from ofd.kit import sitemap

SITEMAPS = [
    "https://www.bundesbank.de/service-sitemap-34041d60a21884ad31dcd7976ab01d50-sitemap_index.xml",
    "https://www.bundesbank.de/service-sitemap-01a59a5d5e114f25a9a55e26583069ec-sitemap_index.xml",
]
INCLUDE = re.compile("/(de/publikationen/(berichte|forschung)/|en/publications/(reports|research)/|de/presse/reden/|en/press/speeches/)")
EXCLUDE = re.compile("")
DIRECT_FILES = False  # True: sitemap entries are the files themselves (PDF etc.), no landing pages
MAX_PDFS = 6  # linked PDFs kept per landing page
EXTRA_DELAY = 0  # seconds slept after every request, on top of the shared throttle (robots.txt crawl-delay)


def fetch(out_dir, limit=None):
    return sitemap.fetch_archive(
        out_dir, limit, SITEMAPS, INCLUDE, EXCLUDE, direct_files=DIRECT_FILES, max_pdfs=MAX_PDFS, extra_delay=EXTRA_DELAY
    )

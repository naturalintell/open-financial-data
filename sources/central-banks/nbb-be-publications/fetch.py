"""Fetch nbb-be-publications: National Bank of Belgium publications (English site).

The National Bank of Belgium site publishes a Drupal sitemap (~14,800 URLs, 4 languages). This fetcher keeps the English 'all publications' pages (about 1,250: Economic Review, Financial Stability Report, working papers, annual reports, prudential and supervisory reports, press-released studies) and downloads their linked PDFs (one document per page, English).

fetch(out_dir, limit=None)
  limit=N    -> N pages/files spread evenly across the whole URL list (so a sample spans all years and sections)
  limit=None -> every selected URL; resumable (existing files are skipped)
Output: pages/<slug>.html (landing page), pdf/<slug>_<n>.pdf (linked PDFs), index.jsonl (url, lastmod, files).
"""

import re

from ofd.kit import sitemap

SITEMAPS = ["https://www.nbb.be/sitemap.xml"]
INCLUDE = re.compile("https://www\\.nbb\\.be/en/publications-research/all-publications/")
EXCLUDE = re.compile("")
DIRECT_FILES = False  # True: sitemap entries are the files themselves (PDF etc.), no landing pages
MAX_PDFS = 3  # linked PDFs kept per landing page
EXTRA_DELAY = 0  # seconds slept after every request, on top of the shared throttle (robots.txt crawl-delay)


def fetch(out_dir, limit=None):
    return sitemap.fetch_archive(
        out_dir, limit, SITEMAPS, INCLUDE, EXCLUDE, direct_files=DIRECT_FILES, max_pdfs=MAX_PDFS, extra_delay=EXTRA_DELAY
    )

"""Fetch norges-bank-publications: Norges Bank publications (English site).

Norges Bank publishes an XML sitemap (~10,400 URLs). This fetcher keeps the English 'news-events/publications' pages (about 1,570: Monetary Policy Report, Financial Stability Report, Working Papers, Staff Memos, Regional Network reports, market surveys, Annual Reports, letters) and their linked PDFs. robots.txt declares Crawl-delay 5, which the fetcher honours.

fetch(out_dir, limit=None)
  limit=N    -> N pages/files spread evenly across the whole URL list (so a sample spans all years and sections)
  limit=None -> every selected URL; resumable (existing files are skipped)
Output: pages/<slug>.html (landing page), pdf/<slug>_<n>.pdf (linked PDFs), index.jsonl (url, lastmod, files).
"""

import re

from ofd.kit import sitemap

SITEMAPS = ["https://www.norges-bank.no/sitemap.xml"]
INCLUDE = re.compile("https://www\\.norges-bank\\.no/en/news-events/publications/")
EXCLUDE = re.compile("")
DIRECT_FILES = False  # True: sitemap entries are the files themselves (PDF etc.), no landing pages
MAX_PDFS = 3  # linked PDFs kept per landing page
EXTRA_DELAY = 5  # seconds slept after every request, on top of the shared throttle (robots.txt crawl-delay)


def fetch(out_dir, limit=None):
    return sitemap.fetch_archive(
        out_dir, limit, SITEMAPS, INCLUDE, EXCLUDE, direct_files=DIRECT_FILES, max_pdfs=MAX_PDFS, extra_delay=EXTRA_DELAY
    )

"""Fetch us-regional-fed-research-publications: Regional Federal Reserve Banks research publications: Richmond, Chicago and Boston.

Three Reserve Bank sites publish full XML sitemaps. This fetcher keeps their research and policy publication pages and the linked PDFs: Richmond Fed (Econ Focus, Working Papers, Economic Quarterly, Economic Brief, Economic Review, annual reports, speeches), Chicago Fed (Working Papers, Chicago Fed Letter, Economic Perspectives, AgLetter, Policy Discussion Papers, speeches, annual reports, occasional papers) and Boston Fed (Research Department Working Papers, New England Economic Review, Communities & Banking, Regional Review, Current Policy Perspectives, Public Policy Discussion Papers, annual reports, speeches). Minneapolis and Cleveland Fed have sitemaps too but their PDFs are served from extension-less media URLs and are left as leads.

fetch(out_dir, limit=None)
  limit=N    -> N pages/files spread evenly across the whole URL list (so a sample spans all years and sections)
  limit=None -> every selected URL; resumable (existing files are skipped)
Output: pages/<slug>.html (landing page), pdf/<slug>_<n>.pdf (linked PDFs), index.jsonl (url, lastmod, files).
"""

import re

from ofd.kit import sitemap

SITEMAPS = ["https://www.richmondfed.org/sitemap.xml", "https://www.chicagofed.org/sitemap.xml", "https://www.bostonfed.org/sitemap.xml"]
INCLUDE = re.compile(
    "richmondfed\\.org/(publications/research/(econ_focus|working_papers|economic_quarterly|economic_brief|economic_review|annual_report)/|press_room/speeches/)|chicagofed\\.org/publications/(working-papers|chicago-fed-letter|economic-perspectives|agletter|policy-discussion-papers|speeches|annual-report|occasional-papers)|bostonfed\\.org/(publications/(research-department-working-paper|new-england-economic-review|communities-and-banking|regional-review|current-policy-perspectives|public-policy-discussion-paper|annual-reports)|news-and-events/speeches)"
)
EXCLUDE = re.compile("")
DIRECT_FILES = False  # True: sitemap entries are the files themselves (PDF etc.), no landing pages
MAX_PDFS = 2  # linked PDFs kept per landing page
EXTRA_DELAY = 0.3  # seconds slept after every request, on top of the shared throttle (robots.txt crawl-delay)


def fetch(out_dir, limit=None):
    return sitemap.fetch_archive(
        out_dir, limit, SITEMAPS, INCLUDE, EXCLUDE, direct_files=DIRECT_FILES, max_pdfs=MAX_PDFS, extra_delay=EXTRA_DELAY
    )

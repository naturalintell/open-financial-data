"""Fetch amf-france-sanctions-and-publications: AMF France: Enforcement Committee decisions, doctrine, annual reports and publications.

The AMF (Autorite des marches financiers) publishes a ~13,800-URL XML sitemap. This fetcher keeps Commission des sanctions decisions (about 456), doctrine positions and instructions, approved professional rules, publications (annual reports, studies, thematic reports), press releases, speeches, consultations and Reglement General pages, with linked PDFs. It skips the investor-protection blacklist pages (disallowed in robots.txt) and the ELI per-article version pages. The Drupal site returns HTTP 429 to fast clients, so the fetcher sleeps one second after every request.

fetch(out_dir, limit=None)
  limit=N    -> N pages/files spread evenly across the whole URL list (so a sample spans all years and sections)
  limit=None -> every selected URL; resumable (existing files are skipped)
Output: pages/<slug>.html (landing page), pdf/<slug>_<n>.pdf (linked PDFs), index.jsonl (url, lastmod, files).
"""

import re

from ofd.kit import sitemap

SITEMAPS = ["https://www.amf-france.org/sitemap.xml"]
INCLUDE = re.compile(
    "/fr/(sanctions-transactions/(decisions-de-la-commission-des-sanctions|transactions)|reglementation/(doctrine|regles-professionnelles-approuvees|reglement-general)|actualites-publications/(publications|communiques|prises-de-parole|consultations-publiques))/"
)
EXCLUDE = re.compile("/eli/")
DIRECT_FILES = False  # True: sitemap entries are the files themselves (PDF etc.), no landing pages
MAX_PDFS = 3  # linked PDFs kept per landing page
EXTRA_DELAY = 1.0  # seconds slept after every request, on top of the shared throttle (robots.txt crawl-delay)


def fetch(out_dir, limit=None):
    return sitemap.fetch_archive(
        out_dir, limit, SITEMAPS, INCLUDE, EXCLUDE, direct_files=DIRECT_FILES, max_pdfs=MAX_PDFS, extra_delay=EXTRA_DELAY
    )

"""Fetch bde-es-publications-archive: Banco de Espana publications archive (PDF files).

The Banco de Espana publishes a sitemap of every downloadable file (https://www.bde.es/f/webbe/INF/assets/xml/sitemap_files.xml, ~31,500 files). This fetcher keeps the PDFs that are prose publications: Boletin Economico and analytical articles, Informe Anual, Informe de Estabilidad Financiera, Memoria de Supervision Bancaria, Documentos de Trabajo (working papers), Occasional Papers, conference and seminar papers, own press notes and policy documents. It drops ECB press releases re-hosted by the BdE (ComunicadosBCE, covered by ecb-monetary-policy-communications), statistical table PDFs (estadisticas) and /app/ per-entity documents. Spanish and English versions are both listed.

fetch(out_dir, limit=None)
  limit=N    -> N pages/files spread evenly across the whole URL list (so a sample spans all years and sections)
  limit=None -> every selected URL; resumable (existing files are skipped)
Output: pages/<slug>.html (landing page), pdf/<slug>_<n>.pdf (linked PDFs), index.jsonl (url, lastmod, files).
"""

import re

from ofd.kit import sitemap

SITEMAPS = ["https://www.bde.es/f/webbe/INF/assets/xml/sitemap_files.xml"]
INCLUDE = re.compile("\\.pdf$")
EXCLUDE = re.compile("ComunicadosBCE|/app/|/estadisticas/|estadisticas/compartido")
DIRECT_FILES = True  # True: sitemap entries are the files themselves (PDF etc.), no landing pages
MAX_PDFS = 2  # linked PDFs kept per landing page
EXTRA_DELAY = 0  # seconds slept after every request, on top of the shared throttle (robots.txt crawl-delay)


def fetch(out_dir, limit=None):
    return sitemap.fetch_archive(
        out_dir, limit, SITEMAPS, INCLUDE, EXCLUDE, direct_files=DIRECT_FILES, max_pdfs=MAX_PDFS, extra_delay=EXTRA_DELAY
    )

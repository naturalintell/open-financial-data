"""Fetch brazil-cvm-fidc-monthly-reports: Brazil CVM FIDC (receivables funds) monthly reports.

Source: CVM open-data portal directory listings (nginx autoindex), files are zips or CSVs,
semicolon-separated, ISO-8859-1.
Directories: ['FIDC/DOC/INF_MENSAL/DADOS/' (2025-01 onward, monthly zips), '.../HIST/' (2013-2024, yearly zips)]

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest file of each directory; zips read through HTTP Range,
                first N lines per member
  limit=None -> every file in every directory, saved as-is (resumable)
"""

from ofd.kit import cvm

BASE = "https://dados.cvm.gov.br/dados/"
DIRS = [
    "FIDC/DOC/INF_MENSAL/DADOS/",
    "FIDC/DOC/INF_MENSAL/DADOS/HIST/",
]  # monthly zips from 2025-01; HIST/ holds one yearly zip for 2013-2024


def fetch(out_dir, limit=None):
    return cvm.fetch_listing(out_dir, limit, BASE, DIRS, sample_bytes_per_line=700, keep=30)

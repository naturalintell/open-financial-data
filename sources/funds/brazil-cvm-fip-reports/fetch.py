"""Fetch brazil-cvm-fip-reports: Brazil CVM FIP (private-equity funds) quarterly and four-monthly reports.

Source: CVM open-data portal directory listings (nginx autoindex), files are zips or CSVs,
semicolon-separated, ISO-8859-1.
Directories: ['FIP/DOC/INF_TRIMESTRAL/DADOS/', 'FIP/DOC/INF_QUADRIMESTRAL/DADOS/']

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest file of each directory; zips read through HTTP Range,
                first N lines per member
  limit=None -> every file in every directory, saved as-is (resumable)
"""

from ofd.kit import cvm

BASE = "https://dados.cvm.gov.br/dados/"
DIRS = ["FIP/DOC/INF_TRIMESTRAL/DADOS/", "FIP/DOC/INF_QUADRIMESTRAL/DADOS/"]


def fetch(out_dir, limit=None):
    return cvm.fetch_listing(out_dir, limit, BASE, DIRS, sample_bytes_per_line=700, keep=30)

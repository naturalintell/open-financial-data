"""Fetch brazil-cvm-fii-reports: Brazil CVM FII (real-estate funds) monthly, quarterly, annual reports and financial statements.

Source: CVM open-data portal directory listings (nginx autoindex), files are zips or CSVs,
semicolon-separated, ISO-8859-1.
Directories: ['FII/DOC/INF_MENSAL/DADOS/', 'FII/DOC/INF_TRIMESTRAL/DADOS/', 'FII/DOC/INF_ANUAL/DADOS/', 'FII/DOC/DFIN/DADOS/']

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest file of each directory; zips read through HTTP Range,
                first N lines per member
  limit=None -> every file in every directory, saved as-is (resumable)
"""

from ofd.kit import cvm

BASE = "https://dados.cvm.gov.br/dados/"
DIRS = ["FII/DOC/INF_MENSAL/DADOS/", "FII/DOC/INF_TRIMESTRAL/DADOS/", "FII/DOC/INF_ANUAL/DADOS/", "FII/DOC/DFIN/DADOS/"]


def fetch(out_dir, limit=None):
    return cvm.fetch_listing(out_dir, limit, BASE, DIRS, sample_bytes_per_line=700, keep=30)

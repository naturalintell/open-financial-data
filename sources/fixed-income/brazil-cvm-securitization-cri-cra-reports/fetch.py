"""Fetch brazil-cvm-securitization-cri-cra-reports: CVM securitisation companies: CRI/CRA monthly reports and financial statements, other securitisation vehicles.

Source: CVM open-data portal directory listings (nginx autoindex), files are zips or CSVs,
semicolon-separated, ISO-8859-1.
Directories: ['SECURIT/DOC/INF_MENSAL_CRI/DADOS/', 'SECURIT/DOC/INF_MENSAL_CRA/DADOS/', 'SECURIT/DOC/INF_MENSAL_OTS/DADOS/', 'SECURIT/DOC/DFIN_CRI/DADOS/', 'SECURIT/DOC/DFIN_CRA/DADOS/']

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest file of each directory; zips read through HTTP Range,
                first N lines per member
  limit=None -> every file in every directory, saved as-is (resumable)
"""

from ofd.kit import cvm

BASE = "https://dados.cvm.gov.br/dados/"
DIRS = [
    "SECURIT/DOC/INF_MENSAL_CRI/DADOS/",
    "SECURIT/DOC/INF_MENSAL_CRA/DADOS/",
    "SECURIT/DOC/INF_MENSAL_OTS/DADOS/",
    "SECURIT/DOC/DFIN_CRI/DADOS/",
    "SECURIT/DOC/DFIN_CRA/DADOS/",
]


def fetch(out_dir, limit=None):
    return cvm.fetch_listing(out_dir, limit, BASE, DIRS, sample_bytes_per_line=700, keep=30)

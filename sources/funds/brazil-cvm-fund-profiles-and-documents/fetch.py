"""Fetch brazil-cvm-fund-profiles-and-documents: Brazilian fund monthly profiles, key-information sheets, trial balances and fund statements.

Source: CVM open-data portal directory listings (nginx autoindex) under /dados/FI/.
Files are zips or plain CSVs, semicolon-separated, ISO-8859-1.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest file of each listed directory; zips are read
                through HTTP Range requests (not downloaded), first N lines per member
  limit=None -> every file in every listed directory, saved as-is (resumable)
"""

from ofd.kit import cvm

BASE = "https://dados.cvm.gov.br/dados/FI/"
DIRS = [
    "DOC/PERFIL_MENSAL/DADOS/",
    "DOC/LAMINA/DADOS/",
    "DOC/BALANCETE/DADOS/",
    "DOC/COMPL/DADOS/",
]  # listing directories, relative to BASE
FILES = ["DOC/EXTRATO/DADOS/extrato_fi.csv"]  # direct files, relative to BASE


def fetch(out_dir, limit=None):
    return cvm.fetch_listing(out_dir, limit, BASE, DIRS, FILES, sample_bytes_per_line=600, keep=20)

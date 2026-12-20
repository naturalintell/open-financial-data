"""Fetch open-banking-uk-api-standards: Open Banking Limited (UK) API standards, documentation and knowledge base.

Downloads the public GitHub repository snapshots (tar.gz from codeload.github.com, no API key or rate limit) of the
Open Banking Implementation Entity's standards:

  read-write-api-docs-pub     Read/Write API (AIS, PIS, CBPII, VRP) documentation, ~900 markdown files (MIT)
  read-write-api-specs        OpenAPI/Swagger specs and JSON schemas for the same APIs
  knowledge-base-pub          knowledge base articles and guidance (MIT)
  opendata-api-docs-pub       Open Data API documentation (branch, ATM, product data) and its spec
  opendata-api-spec-compiled  compiled Open Data API specs
  directory-api-specs         Open Banking Directory API specification (MIT)
  client-registration-api-specs  dynamic client registration spec

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest repositories
  limit=None -> all repositories (about 115 MB, mostly images in the docs repo)
"""

from pathlib import Path

from ofd import http

ORG = "OpenBankingUK"
# smallest first, so sample mode stays small
REPOS = [
    "client-registration-api-specs",
    "directory-api-specs",
    "opendata-api-spec-compiled",
    "read-write-api-specs",
    "knowledge-base-pub",
    "opendata-api-docs-pub",
    "read-write-api-docs-pub",
]
URL = "https://codeload.github.com/%s/%s/tar.gz/refs/heads/master"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for repo in REPOS[: limit if limit is not None else len(REPOS)]:
        dest = out_dir / (repo + ".tar.gz")
        if not dest.exists():
            http.download(URL % (ORG, repo), dest, timeout=600)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d repo snapshots, %d bytes compressed" % (len(files), nbytes)}

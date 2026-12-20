"""Fetch smart-contract-audit-report-pdfs: Smart-contract audit reports published as PDFs (Sherlock, Pashov, Trail of Bits)

Repos: sherlock-protocol/sherlock-reports; pashov/audits; trailofbits/publications
Each repository is read as one codeload.github.com tarball (not the rate-limited GitHub REST API), streamed
with tarfile, and only the matching text files are written out under <out_dir>/<owner>__<repo>/<path>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching files per repo, reading only the first 14 MB of each tarball
  limit=None -> every matching file of every repo (resumable: finished repos are skipped)
"""

from ofd.kit import github

REPOS = [
    ("sherlock-protocol/sherlock-reports", ("audits/",), (".pdf",), 60000000, ()),
    ("pashov/audits", ("",), (".pdf", ".md"), 60000000, ()),
    ("trailofbits/publications", ("reviews/",), (".pdf",), 80000000, ()),
]  # (owner/repo, path prefixes, extensions, max file bytes, excluded path fragments)
SAMPLE_BYTES = 14 * 1024 * 1024


def fetch(out_dir, limit=None):
    return github.fetch_repos(out_dir, REPOS, SAMPLE_BYTES, limit)

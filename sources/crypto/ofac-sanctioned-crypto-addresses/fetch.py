"""Fetch ofac-sanctioned-crypto-addresses: OFAC-sanctioned digital-currency addresses extracted from the SDN list (0xB10C, branch lists)

Repos: 0xB10C/ofac-sanctioned-digital-currency-addresses
Each repository is read as one codeload.github.com tarball (not the rate-limited GitHub REST API), streamed
with tarfile, and only the matching text files are written out under <out_dir>/<owner>__<repo>/<path>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching files per repo, reading only the first 2 MB of each tarball
  limit=None -> every matching file of every repo (resumable: finished repos are skipped)
"""

from ofd.kit import github

REPOS = [
    ("0xB10C/ofac-sanctioned-digital-currency-addresses", ("",), (".txt", ".json", ".md"), 5000000, ())
]  # (owner/repo, path prefixes, extensions, max file bytes, excluded path fragments)
SAMPLE_BYTES = 2 * 1024 * 1024


def fetch(out_dir, limit=None):
    return github.fetch_repos(out_dir, REPOS, SAMPLE_BYTES, limit, ref="refs/heads/lists")

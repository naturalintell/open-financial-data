"""Fetch bitcoin-optech-newsletters: Bitcoin Optech weekly newsletters, topics and blog posts

Repos: bitcoinops/bitcoinops.github.io
Each repository is read as one codeload.github.com tarball (not the rate-limited GitHub REST API), streamed
with tarfile, and only the matching text files are written out under <out_dir>/<owner>__<repo>/<path>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching files per repo, reading only the first 8 MB of each tarball
  limit=None -> every matching file of every repo (resumable: finished repos are skipped)
"""

from ofd.kit import github

REPOS = [
    ("bitcoinops/bitcoinops.github.io", ("_posts/en/", "_topics/en/"), (".md",), 3000000, ())
]  # (owner/repo, path prefixes, extensions, max file bytes, excluded path fragments)
SAMPLE_BYTES = 8 * 1024 * 1024


def fetch(out_dir, limit=None):
    return github.fetch_repos(out_dir, REPOS, SAMPLE_BYTES, limit)

"""Fetch ethereum-lists-chains-and-tokens: Ethereum community registries: EVM chain registry (chainid.network source) and token lists

Repos: ethereum-lists/chains; ethereum-lists/tokens
Each repository is read as one codeload.github.com tarball (not the rate-limited GitHub REST API), streamed
with tarfile, and only the matching text files are written out under <out_dir>/<owner>__<repo>/<path>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching files per repo, reading only the first 6 MB of each tarball
  limit=None -> every matching file of every repo (resumable: finished repos are skipped)
"""

from ofd.kit import github

REPOS = [
    ("ethereum-lists/chains", ("_data/chains/",), (".json",), 3000000, ()),
    ("ethereum-lists/tokens", ("tokens/",), (".json",), 3000000, ()),
]  # (owner/repo, path prefixes, extensions, max file bytes, excluded path fragments)
SAMPLE_BYTES = 6 * 1024 * 1024


def fetch(out_dir, limit=None):
    return github.fetch_repos(out_dir, REPOS, SAMPLE_BYTES, limit)

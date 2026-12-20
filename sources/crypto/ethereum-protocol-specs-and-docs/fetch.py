"""Fetch ethereum-protocol-specs-and-docs: Ethereum developer documentation, execution API specification and execution-specs docs

Repos: ethereum/ethereum-org-website; ethereum/execution-apis; ethereum/execution-specs
Each repository is read as one codeload.github.com tarball (not the rate-limited GitHub REST API), streamed
with tarfile, and only the matching text files are written out under <out_dir>/<owner>__<repo>/<path>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching files per repo, reading only the first 25 MB of each tarball
  limit=None -> every matching file of every repo (resumable: finished repos are skipped)
"""

from ofd.kit import github

REPOS = [
    ("ethereum/ethereum-org-website", ("public/content/",), (".md",), 3000000, ("translations/",)),
    ("ethereum/execution-apis", ("src/", "docs-api/", "docs-releases/", "README.md"), (".md", ".yaml"), 3000000, ("src/tests", "/tests/")),
    ("ethereum/execution-specs", ("docs/",), (".md",), 3000000, ()),
]  # (owner/repo, path prefixes, extensions, max file bytes, excluded path fragments)
SAMPLE_BYTES = 25 * 1024 * 1024


def fetch(out_dir, limit=None):
    return github.fetch_repos(out_dir, REPOS, SAMPLE_BYTES, limit)

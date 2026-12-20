"""Fetch defi-hack-incident-archives: Smart-contract exploit PoCs (DeFiHackLabs) and vulnerability catalogues

Repos: SunWeb3Sec/DeFiHackLabs; kadenzipfel/smart-contract-vulnerabilities; crytic/not-so-smart-contracts; SmartContractSecurity/SWC-registry
Each repository is read as one codeload.github.com tarball (not the rate-limited GitHub REST API), streamed
with tarfile, and only the matching text files are written out under <out_dir>/<owner>__<repo>/<path>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching files per repo, reading only the first 3 MB of each tarball
  limit=None -> every matching file of every repo (resumable: finished repos are skipped)
"""

from ofd.kit import github

REPOS = [
    ("SunWeb3Sec/DeFiHackLabs", ("README.md", "past/", "src/test/"), (".md", ".sol"), 3000000, ()),
    ("kadenzipfel/smart-contract-vulnerabilities", ("vulnerabilities/", "README.md"), (".md",), 3000000, ()),
    ("crytic/not-so-smart-contracts", ("",), (".md",), 3000000, ()),
    ("SmartContractSecurity/SWC-registry", ("entries/",), (".md",), 3000000, ()),
]  # (owner/repo, path prefixes, extensions, max file bytes, excluded path fragments)
SAMPLE_BYTES = 3 * 1024 * 1024


def fetch(out_dir, limit=None):
    return github.fetch_repos(out_dir, REPOS, SAMPLE_BYTES, limit)

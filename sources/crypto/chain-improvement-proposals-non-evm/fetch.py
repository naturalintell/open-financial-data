"""Fetch chain-improvement-proposals-non-evm: Improvement proposals and standards of Solana, Cardano, Polkadot, Stellar, XRPL and Cosmos

Repos: solana-foundation/solana-improvement-documents; cardano-foundation/CIPs; polkadot-fellows/RFCs; stellar/stellar-protocol; XRPLF/XRPL-Standards; cosmos/ics; cosmos/cosmos-sdk
Each repository is read as one codeload.github.com tarball (not the rate-limited GitHub REST API), streamed
with tarfile, and only the matching text files are written out under <out_dir>/<owner>__<repo>/<path>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching files per repo, reading only the first 3 MB of each tarball
  limit=None -> every matching file of every repo (resumable: finished repos are skipped)
"""

from ofd.kit import github

REPOS = [
    ("solana-foundation/solana-improvement-documents", ("proposals/",), (".md",), 3000000, ()),
    ("cardano-foundation/CIPs", ("CIP-", "CPS-"), (".md",), 3000000, ()),
    ("polkadot-fellows/RFCs", ("text/",), (".md",), 3000000, ()),
    ("stellar/stellar-protocol", ("core/", "ecosystem/"), (".md",), 3000000, ()),
    ("XRPLF/XRPL-Standards", ("XLS-", "XRP-Ledger-Standards"), (".md",), 3000000, ()),
    ("cosmos/ics", ("spec/",), (".md",), 3000000, ()),
    ("cosmos/cosmos-sdk", ("docs/architecture/", "x/"), (".md",), 3000000, ("node_modules/",)),
]  # (owner/repo, path prefixes, extensions, max file bytes, excluded path fragments)
SAMPLE_BYTES = 3 * 1024 * 1024


def fetch(out_dir, limit=None):
    return github.fetch_repos(out_dir, REPOS, SAMPLE_BYTES, limit)

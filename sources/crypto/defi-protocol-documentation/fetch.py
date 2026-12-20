"""Fetch defi-protocol-documentation: Developer and protocol documentation of Uniswap, Lido, ENS, Balancer, Arbitrum, Optimism and Chainlink

Repos: Uniswap/docs; lidofinance/docs; ensdomains/docs; balancer/docs-v3; OffchainLabs/arbitrum-docs; ethereum-optimism/docs; smartcontractkit/documentation
Each repository is read as one codeload.github.com tarball (not the rate-limited GitHub REST API), streamed
with tarfile, and only the matching text files are written out under <out_dir>/<owner>__<repo>/<path>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching files per repo, reading only the first 10 MB of each tarball
  limit=None -> every matching file of every repo (resumable: finished repos are skipped)
"""

from ofd.kit import github

REPOS = [
    (
        "Uniswap/docs",
        ("",),
        (".md", ".mdx"),
        3000000,
        (
            ".agents/",
            "node_modules/",
            "i18n/",
            "translations/",
            "versioned_docs/",
            "/CHANGELOG",
            "CLAUDE.md",
            "AGENTS.md",
            ".github/",
            ".claude/",
            "archive/",
        ),
    ),
    (
        "lidofinance/docs",
        ("",),
        (".md", ".mdx"),
        3000000,
        (
            ".agents/",
            "node_modules/",
            "i18n/",
            "translations/",
            "versioned_docs/",
            "/CHANGELOG",
            "CLAUDE.md",
            "AGENTS.md",
            ".github/",
            ".claude/",
        ),
    ),
    (
        "ensdomains/docs",
        ("",),
        (".md", ".mdx"),
        3000000,
        (
            ".agents/",
            "node_modules/",
            "i18n/",
            "translations/",
            "versioned_docs/",
            "/CHANGELOG",
            "CLAUDE.md",
            "AGENTS.md",
            ".github/",
            ".claude/",
        ),
    ),
    (
        "balancer/docs-v3",
        ("",),
        (".md", ".mdx"),
        3000000,
        (
            ".agents/",
            "node_modules/",
            "i18n/",
            "translations/",
            "versioned_docs/",
            "/CHANGELOG",
            "CLAUDE.md",
            "AGENTS.md",
            ".github/",
            ".claude/",
        ),
    ),
    (
        "OffchainLabs/arbitrum-docs",
        ("",),
        (".md", ".mdx"),
        3000000,
        (
            ".agents/",
            "node_modules/",
            "i18n/",
            "translations/",
            "versioned_docs/",
            "/CHANGELOG",
            "CLAUDE.md",
            "AGENTS.md",
            ".github/",
            ".claude/",
        ),
    ),
    (
        "ethereum-optimism/docs",
        ("",),
        (".md", ".mdx"),
        3000000,
        (
            ".agents/",
            "node_modules/",
            "i18n/",
            "translations/",
            "versioned_docs/",
            "/CHANGELOG",
            "CLAUDE.md",
            "AGENTS.md",
            ".github/",
            ".claude/",
        ),
    ),
    (
        "smartcontractkit/documentation",
        ("src/content/",),
        (".md", ".mdx"),
        3000000,
        (
            ".agents/",
            "node_modules/",
            "i18n/",
            "translations/",
            "versioned_docs/",
            "/CHANGELOG",
            "CLAUDE.md",
            "AGENTS.md",
            ".github/",
            ".claude/",
        ),
    ),
]  # (owner/repo, path prefixes, extensions, max file bytes, excluded path fragments)
SAMPLE_BYTES = 10 * 1024 * 1024


def fetch(out_dir, limit=None):
    return github.fetch_repos(out_dir, REPOS, SAMPLE_BYTES, limit)

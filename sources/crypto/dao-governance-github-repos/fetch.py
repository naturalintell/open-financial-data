"""Fetch dao-governance-github-repos: Governance repositories of Sky/Maker, Optimism, Yearn, Uniswap, Arbitrum, Lido and Aave

Repos: sky-ecosystem/community; ethereum-optimism/OPerating-manual; yearn/yips; Uniswap/governance; ArbitrumFoundation/governance; lidofinance/lido-improvement-proposals; bgd-labs/aave-governance-v3; aave/aip
Each repository is read as one codeload.github.com tarball (not the rate-limited GitHub REST API), streamed
with tarfile, and only the matching text files are written out under <out_dir>/<owner>__<repo>/<path>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N matching files per repo, reading only the first 4 MB of each tarball
  limit=None -> every matching file of every repo (resumable: finished repos are skipped)
"""

from ofd.kit import github

REPOS = [
    (
        "sky-ecosystem/community",
        ("",),
        (".md",),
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
        "ethereum-optimism/OPerating-manual",
        ("",),
        (".md",),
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
        "yearn/yips",
        ("",),
        (".md",),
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
        "Uniswap/governance",
        ("",),
        (".md",),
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
        "ArbitrumFoundation/governance",
        ("",),
        (".md",),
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
        "lidofinance/lido-improvement-proposals",
        ("",),
        (".md",),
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
        "bgd-labs/aave-governance-v3",
        ("",),
        (".md",),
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
        "aave/aip",
        ("",),
        (".md",),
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
SAMPLE_BYTES = 4 * 1024 * 1024


def fetch(out_dir, limit=None):
    return github.fetch_repos(out_dir, REPOS, SAMPLE_BYTES, limit)

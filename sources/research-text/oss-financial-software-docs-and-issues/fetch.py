"""Fetch oss-financial-software-docs-and-issues: documentation prose and issue-tracker discussion of open-source
financial software (accounting, risk/pricing libraries, trading frameworks, core-banking, financial ontologies).

Construction (method "extract"): per repository download the GitHub source tarball
  https://codeload.github.com/<owner>/<repo>/tar.gz/HEAD
keep only prose files (.md .rst .txt .adoc, under size caps, no tests/changelogs/locale/vendor) and write them as JSON lines
{repo, path, text}. Then page the issue tracker (REST, issues + PRs with bodies) into <repo>.issues.jsonl.
Issues use the unauthenticated GitHub API (60 requests/hour) unless GITHUB_TOKEN is set in .env (optional, read-only public data).

fetch(out_dir, limit=None)
  limit=N    -> first 2 repos (ledger/ledger, beancount/beancount), docs capped at N files each, one issues page of N items
  limit=None -> every repo in REPOS, all prose files, all issue pages (resumable: finished repos are skipped)
"""

import io
import json
import tarfile
from pathlib import Path

from ofd import config, http

REPOS = [
    "ledger/ledger",
    "beancount/beancount",
    "beancount/fava",
    "simonmichael/hledger",
    "lballabio/QuantLib",
    "lballabio/QuantLib-SWIG",
    "GnuCash/gnucash",
    "frappe/erpnext",
    "apache/fineract",
    "OpenBB-finance/OpenBB",
    "QuantConnect/Lean",
    "freqtrade/freqtrade",
    "ccxt/ccxt",
    "quantopian/zipline",
    "mementum/backtrader",
    "OpenSourceRisk/Engine",
    "finos/common-domain-model",
    "finos/legend-engine",
    "edmcouncil/fibo",
    "openfisca/openfisca-core",
    "OCA/account-financial-tools",
    "hummingbot/hummingbot",
    "AI4Finance-Foundation/FinRL",
    "microsoft/qlib",
]
EXT = (".md", ".rst", ".txt", ".adoc")
SKIP = (
    "node_modules",
    "/vendor/",
    "/test",
    "changelog",
    "license",
    "/po/",
    "/locale",
    "/i18n/",
    "requirements",
    "/third_party",
    "/examples/",
    "/datas/",
    "wiki/exchanges",
    "wiki/comparisons",
)
MAX_FILE = 1_000_000
MAX_TAR = 300_000_000


def _docs(repo, dest, limit):
    r = http.get("https://codeload.github.com/%s/tar.gz/HEAD" % repo, max_bytes=MAX_TAR, timeout=300)
    tf = tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz")
    n = 0
    with open(dest, "w", encoding="utf-8") as fh:
        for m in tf:
            low = m.name.lower()
            if not m.isfile() or not low.endswith(EXT) or m.size > MAX_FILE or m.size < 200 or any(s in low for s in SKIP):
                continue
            text = tf.extractfile(m).read().decode("utf-8", "replace")
            fh.write(json.dumps({"repo": repo, "path": m.name.split("/", 1)[-1], "text": text}, ensure_ascii=False) + "\n")
            n += 1
            if limit and n >= limit:
                break
    return n


def _issues(repo, dest, limit):
    token = config.get("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    n, page, complete = 0, 1, True
    part = Path(str(dest) + ".part")  # renamed only when the repo finished, so a re-run redoes interrupted repos
    with open(part, "w", encoding="utf-8") as fh:
        while True:
            per = min(100, limit) if limit else 100
            try:
                rows = http.get_json(
                    "https://api.github.com/repos/%s/issues" % repo,
                    params={"state": "all", "per_page": per, "page": page},
                    headers=headers,
                    retries=1,
                )
            except http.FetchError as e:  # unauthenticated limit is 60 requests/hour; set GITHUB_TOKEN for the full run
                if e.status in (403, 429):
                    print("GitHub API rate limit reached for %s (set GITHUB_TOKEN); issues stopped at %d" % (repo, n))
                    if n == 0:  # nothing fetched: do not report an empty tracker as a success
                        part.unlink()
                        raise
                    complete = bool(not token)  # without a token the capped result is the intended outcome; with one, retry later
                    break
                raise
            if not isinstance(rows, list) or not rows:
                break
            for it in rows:
                fh.write(
                    json.dumps(
                        {
                            "repo": repo,
                            "number": it.get("number"),
                            "title": it.get("title"),
                            "state": it.get("state"),
                            "created_at": it.get("created_at"),
                            "comments": it.get("comments"),
                            "pull_request": "pull_request" in it,
                            "body": it.get("body"),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                n += 1
            if limit or len(rows) < per or (not token and page >= 5):
                break
            page += 1
    if complete:
        part.replace(dest)
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    repos = REPOS[:2] if limit is not None else REPOS
    files, docs, issues = [], 0, 0
    for repo in repos:
        stem = repo.replace("/", "__")
        d, i = out_dir / (stem + ".docs.jsonl"), out_dir / (stem + ".issues.jsonl")
        if limit is None and d.exists() and i.exists():
            continue
        docs += _docs(repo, d, limit)
        issues += _issues(repo, i, limit)
        files += [str(x) for x in (d, i) if x.exists()]
    return {
        "files": files,
        "records": docs + issues,
        "notes": "%d prose files and %d issue/PR bodies from %d repos" % (docs, issues, len(repos)),
    }

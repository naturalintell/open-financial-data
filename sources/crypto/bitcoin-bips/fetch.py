"""Fetch bitcoin-bips: Bitcoin and Lightning protocol standards text: BIPs and BOLTs.

Repos: bitcoin/bips (bip-*.mediawiki and .md, Bitcoin Improvement Proposals; BIPs are licensed individually,
mostly BSD-2-Clause, CC0 or public domain) and lightning/bolts (Basis of Lightning Technology, CC-BY).
One tree call per repo (GitHub git-tree API) then each markdown file from raw.githubusercontent.com.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N text files of each repo
  limit=None -> every .mediawiki/.md file (resumable: existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

REPOS = [  # (owner/repo, branch, path prefixes)
    ("bitcoin/bips", "master", ("",)),
    ("lightning/bolts", "master", ("",)),
]
TEXT_EXT = (".mediawiki", ".md")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total, manifest = [], 0, []
    for repo, branch, prefixes in REPOS:
        tree = http.get_json(
            "https://api.github.com/repos/%s/git/trees/%s" % (repo, branch),
            params={"recursive": "1"},
            headers={"Accept": "application/vnd.github+json"},
        )
        entries = sorted(
            (t["path"], t["size"], t["sha"])
            for t in tree["tree"]
            if t["type"] == "blob" and t["path"].endswith(TEXT_EXT) and t["path"].startswith(prefixes)
        )
        if limit is not None:
            entries = entries[:limit]
        for path, size, sha in entries:
            dest = out_dir / repo.replace("/", "__") / path
            if not (dest.exists() and dest.stat().st_size == size):
                http.download("https://raw.githubusercontent.com/%s/%s/%s" % (repo, branch, path), dest)
            files.append(str(dest))
            total += size
            manifest.append({"repo": repo, "path": path, "bytes": size, "blob_sha": sha})
    (out_dir / "manifest.jsonl").write_text("".join(json.dumps(m) + "\n" for m in manifest), encoding="utf-8")
    return {
        "files": files[:25] + [str(out_dir / "manifest.jsonl")],
        "records": len(files),
        "notes": "%d text files, %.2f MB from %d repos" % (len(files), total / 1e6, len(REPOS)),
    }

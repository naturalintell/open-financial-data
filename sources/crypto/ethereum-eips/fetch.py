"""Fetch ethereum-eips: Ethereum standards text: EIPs, ERCs, RIPs and consensus-layer specs.

Repos (all CC0-1.0): ethereum/EIPs (EIPS/*.md protocol proposals), ethereum/ERCs (ERCS/*.md application-layer
standards such as ERC-20/721/4626), ethereum/RIPs (rollup proposals) and ethereum/consensus-specs (specs/**.md).
One tree call per repo (GitHub git-tree API) then each markdown file from raw.githubusercontent.com.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N markdown files of each repo
  limit=None -> all markdown files under the listed paths (resumable: existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

REPOS = [  # (owner/repo, branch, path prefixes)
    ("ethereum/EIPs", "master", ("EIPS/",)),
    ("ethereum/ERCs", "master", ("ERCS/",)),
    ("ethereum/RIPs", "master", ("RIPS/",)),
    ("ethereum/consensus-specs", "master", ("specs/",)),
]
TEXT_EXT = (".md",)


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
        "notes": "%d markdown files, %.2f MB from %d repos" % (len(files), total / 1e6, len(REPOS)),
    }

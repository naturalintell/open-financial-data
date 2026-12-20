"""Fetch china-lawrefbook-laws: LawRefBook/Laws, a GitHub mirror of Chinese laws, administrative regulations,
judicial interpretations, ministerial rules (部门规章) and local regulations as Markdown, one file per instrument.

Source texts come from the National Laws and Regulations Database (flk.npc.gov.cn), the national rules library
(gov.cn/zhengce/xxgk/gjgzk) and zh.wikisource.org.  Layout: <category>/<name>(<date>).md, 部门规章/<ministry>/..., DLC/<region>/...

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the git tree listing (tree.json) plus N Markdown files (default 20), spread over the
                financial regulators (CSRC, NFRA, PBOC, MOF, tax) and the 经济法 / 民法商法 statutes.
  limit=None -> the whole repository as one codeload tarball (about 100 MB), resumable by size check.
"""

import json
import urllib.parse
from pathlib import Path

from ofd import http

API = "https://api.github.com/repos/LawRefBook/Laws/git/trees/master?recursive=1"
RAW = "https://raw.githubusercontent.com/LawRefBook/Laws/master/"
TARBALL = "https://codeload.github.com/LawRefBook/Laws/tar.gz/refs/heads/master"
PRIORITY = (
    "部门规章/中国证券监督管理委员会/",
    "部门规章/国家金融监督管理总局/",
    "部门规章/中国人民银行/",
    "经济法/",
    "民法商法/",
    "部门规章/财政部/",
    "部门规章/国家税务总局/",
    "行政法规/",
)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = http.get_json(API)["tree"]
    md = [t for t in tree if t["type"] == "blob" and t["path"].endswith(".md") and not t["path"].endswith("_index.md")]
    (out_dir / "tree.json").write_text(json.dumps(md, ensure_ascii=False), encoding="utf-8")
    files = [str(out_dir / "tree.json")]
    total = sum(t["size"] for t in md)
    if limit is not None:
        pick = []
        per = max(1, limit // len(PRIORITY))
        for pre in PRIORITY:
            hits = [t for t in md if t["path"].startswith(pre)]
            hits.sort(key=lambda t: -t["size"])
            pick += hits[:per]
        pick = (pick + [t for t in md if t not in pick])[: max(limit, 1)]
        for t in pick:
            dest = out_dir / "md" / t["path"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(http.get_text(RAW + urllib.parse.quote(t["path"])), encoding="utf-8")
            files.append(str(dest))
        return {
            "files": files,
            "records": len(pick),
            "notes": "%d markdown instruments, %.0f MB in the repo; sample %d files" % (len(md), total / 1e6, len(pick)),
        }
    dest = out_dir / "LawRefBook-Laws-master.tar.gz"
    if not (dest.exists() and dest.stat().st_size > 10_000_000):
        http.download(TARBALL, dest, timeout=600)
    files.append(str(dest))
    return {"files": files, "records": len(md), "notes": "full repository tarball; %d markdown instruments" % len(md)}

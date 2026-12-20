"""Fetch hf-audit-report-archive: smart-contract security audit reports from ~35 audit firms (gcf3711/audit-report-archive).

The Hugging Face dataset repo holds the original PDF/HTML/Markdown reports under reports/<firm>/ and one
catalog/<firm>.json per firm with project, date, canonical report_url, sha256 and size. This fetcher lists the repo
tree through the HF API, reads every catalog, and downloads the report files. Code4rena (terms forbid bulk
use and ML training), and Sherlock, Pashov and Trail of Bits (already in smart-contract-audit-report-pdfs) are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample: catalogs of all firms, plus N reports round-robin across firms, each under 1.5 MB
  limit=None -> every remaining report (about 5,500 files, 4.5 GB), resumable by file size check
"""

import json
from pathlib import Path

from ofd import http

REPO = "gcf3711/audit-report-archive"
API = "https://huggingface.co/api/datasets/" + REPO
RAW = "https://huggingface.co/datasets/" + REPO + "/resolve/main/"
SKIP_FIRMS = {"code4rena", "sherlock", "trailofbits", "pashov"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = {s["rfilename"] for s in http.get_json(API)["siblings"]}
    catalogs = sorted(f for f in tree if f.startswith("catalog/"))
    by_firm, ncat = {}, 0
    files = []
    for c in catalogs:
        firm = c.split("/")[1][:-5]
        if firm in SKIP_FIRMS:
            continue
        rows = http.get_json(RAW + c)
        ncat += len(rows)
        dest = out_dir / c
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        files.append(c)
        for r in rows:
            lp = (r.get("local_path") or "").replace("data/reports/", "reports/", 1)
            if lp in tree:
                by_firm.setdefault(firm, []).append((lp, r.get("size_bytes") or 0))
    todo = []
    if limit is None:
        for firm in sorted(by_firm):
            todo += by_firm[firm]
    else:
        queues = {f: sorted([x for x in v if x[1] < 1_500_000], key=lambda x: x[1]) for f, v in by_firm.items()}
        i = 0
        firms = sorted(queues)
        while len(todo) < limit and any(queues.values()):
            f = firms[i % len(firms)]
            i += 1
            if queues[f]:
                todo.append(queues[f].pop(len(queues[f]) // 2))
    got = 0
    for lp, size in todo:
        dest = out_dir / lp
        if dest.exists() and size and dest.stat().st_size == size:
            files.append(lp)
            got += 1
            continue
        http.download(RAW + lp, dest)
        files.append(lp)
        got += 1
    return {
        "files": files,
        "records": got,
        "notes": "%d catalog rows from %d firms (excl. %s); %d report files downloaded"
        % (ncat, len(by_firm), ",".join(sorted(SKIP_FIRMS)), got),
    }

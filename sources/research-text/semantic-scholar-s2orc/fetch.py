"""Fetch semantic-scholar-s2orc: Semantic Scholar Academic Graph datasets (papers, abstracts, citations, S2ORC full text, embeddings).

Allen Institute for AI publishes release-based bulk datasets through the Datasets API
(https://api.semanticscholar.org/datasets/v1/release/latest/dataset/<name>): papers, abstracts, authors, citations, tldrs, s2orc
(full-text parsed from open-access PDFs, ~12M+ papers), paper-ids, embeddings. The release index is keyless, but listing a dataset's
download URLs needs a free API key (x-api-key). Each dataset is a list of pre-signed S3 .jsonl.gz shard URLs.
Needs S2_API_KEY (config.require raises NeedsSetup if missing).

fetch(out_dir, limit=None)
  limit=N  -> sample: the 'abstracts' dataset's first shard, first 2 MB
  limit=None -> shards of DATASETS from the latest release, resumable (existing files skipped); shard URLs expire after
              a few hours, so the list is requested fresh at the start of each run.
"""

from pathlib import Path

from ofd import config, http

BASE = "https://api.semanticscholar.org/datasets/v1"
DATASETS = ["abstracts", "papers", "s2orc", "citations", "authors", "tldrs"]


def fetch(out_dir, limit=None):
    key = config.require(
        "S2_API_KEY",
        "Free key: https://www.semanticscholar.org/product/api#api-key-form (fill the form, key is emailed; put S2_API_KEY=... in .env)",
    )
    hdr = {"x-api-key": key}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rel = http.get_json(BASE + "/release/latest")["release_id"]
    got = []
    for name in ["abstracts"] if limit is not None else DATASETS:
        info = http.get_json("%s/release/%s/dataset/%s" % (BASE, rel, name), headers=hdr)
        files = info.get("files") or []
        for i, url in enumerate(files[:1] if limit is not None else files):
            dest = out_dir / name / ("%s-%05d.jsonl.gz" % (name, i))
            if dest.exists():
                continue
            http.download(url, dest, max_bytes=2_000_000 if limit is not None else None, timeout=900)
            got.append(str(dest))
    return {"files": got[:20], "records": len(got), "notes": "release %s, %d shard files" % (rel, len(got))}

"""Fetch nemotron-cc-finance: Nemotron-CC (hosted by Common Crawl): globally deduplicated English web text, 99 crawls

Nemotron-CC (NVIDIA, arXiv 2412.02595) is hosted by Common Crawl as static files with no key: 4.4T globally
deduplicated original tokens plus 1.9T synthetic rephrasings, CC-MAIN-2013-20 .. CC-MAIN-2024-30, in five quality buckets.
Only the kind=actual (original text) files are selected here; the synthetic files are rewrites by an LLM.

  listing : https://data.commoncrawl.org/contrib/Nemotron/Nemotron-CC/data-jsonl.paths.gz
  file    : https://data.commoncrawl.org/contrib/Nemotron/Nemotron-CC/data-jsonl/quality=<q>/kind=actual/kind2=actual/<crawl>-part-NNNNN.jsonl.zstd

fetch(out_dir, limit=None)
  limit=N    -> sample: N shard files spread across the listing, each cut to its first 2 MB, decoded to
                JSON lines (needs the `zstd` binary for .zst; otherwise the raw prefix is kept) - same listing and
                requests as the full run, fewer of them.
  limit=None -> every shard of the selected partitions, resumable (existing files are skipped), kept as the
                original compressed files. Finance selection is a downstream step (see source.json size.method).
"""

from pathlib import Path

from ofd import http
from ofd.kit import shards


BASE = "https://data.commoncrawl.org/"
LISTING = BASE + "contrib/Nemotron/Nemotron-CC/data-jsonl.paths.gz"


def _paths():
    import gzip

    raw = http.get(LISTING, accept_gzip=False).content
    lines = gzip.decompress(raw).decode().split()
    return [BASE + p for p in lines if "/kind=actual/" in p]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = _paths()
    if limit is not None:
        files, docs, notes = shards.sample_shards(urls, limit, "zst", out_dir)
        return {
            "files": files,
            "records": docs,
            "notes": "%d of %d actual-text shards; %s" % (limit, len(urls), "; ".join(notes) or "decoded prefixes"),
        }
    files = shards.download_shards(urls, out_dir, [{"url": u} for u in urls])
    return {
        "files": files[:50],
        "records": len(urls),
        "notes": "%d actual-text shards (~350 MB each), %d downloaded this run" % (len(urls), len(files)),
    }

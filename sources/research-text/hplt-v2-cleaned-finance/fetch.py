"""Fetch hplt-v2-cleaned-finance: HPLT 2.0 cleaned English web text (Internet Archive and Common Crawl crawls)

HPLT 2.0 (CC0 for the compilation) publishes the cleaned, deduplicated English collection as 160 static
files, no key:

  listing : https://data.hplt-project.org/two/cleaned/eng_Latn_map.txt
  file    : https://data.hplt-project.org/two/cleaned/eng_Latn/<n>.jsonl.zst   (about 36-46 GB each)
Records carry text, url, crawl id, collection and document-quality scores.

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


LISTING = "https://data.hplt-project.org/two/cleaned/eng_Latn_map.txt"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = http.get_text(LISTING).split()
    if limit is not None:
        files, docs, notes = shards.sample_shards(urls, limit, "zst", out_dir)
        return {
            "files": files,
            "records": docs,
            "notes": "%d of %d shards; %s" % (limit, len(urls), "; ".join(notes) or "decoded prefixes"),
        }
    files = shards.download_shards(urls, out_dir, [{"url": u} for u in urls])
    return {
        "files": files[:50],
        "records": len(urls),
        "notes": "%d shards of about 40 GB (about 6.5 TB), %d downloaded this run" % (len(urls), len(files)),
    }

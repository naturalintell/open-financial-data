"""Fetch redpajama-v2-cc-finance: RedPajama-Data-V2: 84 Common Crawl snapshots (CCNet), English head and middle partitions

Together AI's RedPajama-V2 publishes document text, quality signals, duplicate ids and MinHash signatures as static
files, no key. Text files are json.gz with one document per line (`raw_content`, `url`, `language`...).

  listing : https://data.together.xyz/redpajama-data-v2/v1.0.0/listings/en-<snapshot>-head_middle.txt  (84 snapshots; the all-language
            urls/document-urls.txt is 6.3M lines and 403s a default python User-Agent)
  file    : https://data.together.xyz/redpajama-data-v2/v1.0.0/documents/<snapshot>/<shard>/<lang>_<partition>.json.gz
Only English head+middle files are selected (the tail partition is the low-quality remainder).

fetch(out_dir, limit=None)
  limit=N    -> sample: N shard files spread across the listing, each cut to its first 2 MB, decoded to
                JSON lines (needs the `zstd` binary for .zst; otherwise the raw prefix is kept) - same listing and
                requests as the full run, fewer of them.
  limit=None -> every shard of the selected partitions, resumable (existing files are skipped), kept as the
                original compressed files. Finance selection is a downstream step (see source.json size.method).
"""

import re
from pathlib import Path

from ofd import http
from ofd.kit import shards


BASE = "https://data.together.xyz/redpajama-data-v2/v1.0.0/"
SCRIPT = "https://huggingface.co/datasets/togethercomputer/RedPajama-Data-V2/raw/main/RedPajama-Data-V2.py"


def _snapshots():
    """The 84 snapshot ids, read from the dataset's own loader script (_CC_SNAPSHOT_IDS)."""
    txt = http.get_text(SCRIPT)
    block = txt.split("_CC_SNAPSHOT_IDS = (", 1)[1].split(")", 1)[0]
    return re.findall(r'"(\d{4}-\d{2})"', block)


def _urls(snaps):
    out = []
    for snap in snaps:
        lines = http.get_text(BASE + "listings/en-%s-head_middle.txt" % snap).split()
        out += [BASE + "documents/%s.json.gz" % l for l in lines]
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    snaps = _snapshots()
    if limit is not None:
        urls = _urls(shards.spread(snaps, max(1, limit)))
        files, docs, notes = shards.sample_shards(urls, limit, "gz", out_dir)
        return {
            "files": files,
            "records": docs,
            "notes": "%d files from snapshots spread over %d; %s" % (limit, len(snaps), "; ".join(notes) or "decoded prefixes"),
        }
    urls = _urls(snaps)
    files = shards.download_shards(urls, out_dir, [{"url": u} for u in urls])
    return {
        "files": files[:50],
        "records": len(urls),
        "notes": "%d English head/middle files, %d downloaded this run" % (len(urls), len(files)),
    }

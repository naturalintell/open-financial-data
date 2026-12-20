"""Fetch allenai-c4-en-finance: C4 en (Colossal Clean Crawled Corpus, Common Crawl April 2019)

Hugging Face allenai/c4, config en (ODC-By 1.0): 1,024 train shards + 8 validation shards of json.gz, one document
per line with text, url and timestamp. The realnewslike, noblocklist and en.noclean variants are separate configs
(the realnewslike subset is catalogued as allenai-c4-realnewslike).

  file : https://huggingface.co/datasets/allenai/c4/resolve/main/en/c4-train.<00000..01023>-of-01024.json.gz

fetch(out_dir, limit=None)
  limit=N    -> sample: N shard files spread across the listing, each cut to its first 2 MB, decoded to
                JSON lines (json.gz, decoded with zlib) - same requests as the full run, fewer of them.
  limit=None -> every shard of the selected partitions, resumable (existing files are skipped), kept as the
                original compressed files. Finance selection is a downstream step (see source.json size.method).
"""

from pathlib import Path

from ofd.kit import shards


RESOLVE = "https://huggingface.co/datasets/allenai/c4/resolve/main/en/c4-train.%05d-of-01024.json.gz"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = [RESOLVE % i for i in range(1024)]
    if limit is not None:
        files, docs, notes = shards.sample_shards(urls, limit, "gz", out_dir)
        return {"files": files, "records": docs, "notes": "%d of 1024 train shards; %s" % (limit, "; ".join(notes) or "decoded prefixes")}
    files = shards.download_shards(urls, out_dir, [{"url": u} for u in urls])
    return {"files": files[:50], "records": len(urls), "notes": "1024 shards of about 320 MB, %d downloaded this run" % len(files)}

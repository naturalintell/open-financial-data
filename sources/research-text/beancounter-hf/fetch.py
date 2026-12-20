"""Fetch beancounter-hf: BeanCounter (cleaned text of SEC EDGAR filings 1996-2023) from Hugging Face.

Dataset bradfordlevy/BeanCounter (ODC-By), Wang and Levy, NeurIPS 2024. Gzipped JSON lines, one line per filing
attachment: accession, filename, text, type_filing, type_attachment, date, ts_accept. Folders on the Hub:
  train/      512 shards  "clean" configuration, 159B tokens
  deduped/    220 shards  "default" configuration, 111B tokens, de-duplicated by document
  fraud/                  filings from periods of fraud named in SEC enforcement releases
  sample/                 1 percent random sample of deduped, stratified by year
  validation/             100 MB of filings from January and February 2024
Files are plain HTTPS downloads from the Hub (no token, no login). The file list and sizes come from the Hub API.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first 3 MB of each of the first min(N, 2) sample/ shards, gunzipped and cut at the last
                full line.
  limit=None -> every shard of deduped/, fraud/, sample/ and validation/ (about 66 GB), resumable. Set FOLDERS to add
                train/ (another 152 GB): it is the same text before de-duplication.
"""

import zlib
from pathlib import Path

from ofd import http

REPO = "bradfordlevy/BeanCounter"
HUB = "https://huggingface.co"
FOLDERS = ("deduped", "fraud", "sample", "validation")


def _files():
    info = http.get_json("%s/api/datasets/%s?blobs=true" % (HUB, REPO))
    return [(s["rfilename"], s.get("size") or 0) for s in info.get("siblings") or [] if s["rfilename"].endswith(".jsonl.gz")]


def _url(name):
    return "%s/datasets/%s/resolve/main/%s" % (HUB, REPO, name)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _files()
    total = sum(size for _, size in files)
    got = []
    records = 0
    if limit is not None:
        pick = sorted(name for name, _ in files if name.startswith("sample/"))[: max(1, min(limit, 2))]
        for name in pick:
            raw = http.get(_url(name), max_bytes=3_000_000).content
            text = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
            text = text[: text.rfind(b"\n") + 1]
            dest = out_dir / name.replace("/", "_").replace(".gz", "")
            dest.write_bytes(text)
            records += text.count(b"\n")
            got.append(str(dest))
    else:
        for name, _ in files:
            if name.split("/")[0] not in FOLDERS:
                continue
            dest = out_dir / name
            if dest.exists() and dest.stat().st_size > 0:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            http.download(_url(name), dest, timeout=900)
            got.append(str(dest))
        records = len(got)
    return {"files": got, "records": records, "notes": "%d shards in repo, %.1f GB gzipped" % (len(files), total / 1e9)}

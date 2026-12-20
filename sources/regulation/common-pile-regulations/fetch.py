"""Fetch common-pile-regulations: Common Pile v0.1 "regulations" (Regulations.gov plain-text documents).

Hugging Face dataset common-pile/regulations: 7 gzip JSON-lines shards (v0/0000N_regulations.jsonl.gz, 1.34 GB in all),
225,196 documents from 14 agencies (SEC, FERC, EPA, FDA, FAA, FEMA, USCG, ...). Each line has id (regulations.gov
document id), document_type, posted_date, title, text, agency, source, metadata (licence + download URL).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N complete records of each shard that is read, taken from a Range-limited
                prefix of the remote .gz (1.5 MB of shards 0, 4, 6 and 14 MB of shard 1, which holds the start of the SEC block)
  limit=None -> all 7 shards as the original .jsonl.gz files (resumable: existing files are skipped). Filter on the
                "agency" field (sec, ferc ...) downstream.
"""

import json
import zlib
from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/common-pile/regulations/resolve/main/v0/%05d_regulations.jsonl.gz"
SHARDS = list(range(7))
# The shards are ordered by agency (EPA/DOT first, SEC starts about 12.5 MB into shard 1, FERC fills shard 4, FEMA/FERC end
# shard 6), so the sample takes a head from several shards and the SEC part of shard 1 from a 14 MB Range prefix.
SAMPLE_PLAN = [(0, 1_500_000, "head"), (1, 14_000_000, "sec"), (4, 1_500_000, "head"), (6, 1_500_000, "head")]


def _prefix_records(url, n, prefix_bytes, where):
    """n complete JSON lines of a remote .jsonl.gz read from a Range-limited prefix: the first n records ("head") or the first n SEC records ("sec")."""
    raw = http.get(url, max_bytes=prefix_bytes).content
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    text = d.decompress(raw)
    lines = text.split(b"\n")[:-1]  # the last element is a truncated line
    recs = [json.loads(x) for x in lines]
    if where == "sec":  # SEC rulemaking documents and comment letters
        recs = [r for r in recs if r["agency"] == "sec"]
    return recs[:n], len(raw)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        per = max(1, limit // len(SAMPLE_PLAN))
        for i, nbytes, where in SAMPLE_PLAN:
            recs, nraw = _prefix_records(BASE % i, per, nbytes, where)
            dest = out_dir / ("shard%05d.sample.jsonl" % i)
            with open(dest, "w", encoding="utf-8") as fh:
                for r in recs:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            files.append(str(dest))
            n += len(recs)
        return {
            "files": files,
            "records": n,
            "notes": "%d records from %d shards (Range-limited prefixes, SEC records from shard 1)" % (n, len(SAMPLE_PLAN)),
        }
    for i in SHARDS:
        dest = out_dir / ("%05d_regulations.jsonl.gz" % i)
        if not dest.exists():
            http.download(BASE % i, dest, timeout=900)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "downloaded %d gzip shards (225,196 documents)" % len(files)}

"""Fetch openalex: the OpenAlex scholarly graph snapshot (works, authors, sources, institutions, topics, funders, publishers, awards).

Official snapshot on S3 (public, no key, no AWS account needed): https://openalex.s3.amazonaws.com/data/jsonl/<entity>/
Each entity has manifest.json (file list with record counts) and gzip JSON-lines partitions
updated_date=YYYY-MM-DD/part_NNNN.gz. Works records carry title, abstract_inverted_index, authorships,
primary_topic, concepts, referenced_works, cited_by_count, open_access, DOI and PMID.

fetch(out_dir, limit=None)
  limit=N  -> sample: the small entities' first partition (topics, funders, publishers) and the first 4 MB of the
              newest works partition, decompressed to <entity>/sample.jsonl (up to N works kept)
  limit=None -> every partition of every entity listed in ENTITIES, resumable (existing .gz skipped).
              Works alone is ~675 GB gzip; restrict ENTITIES or filter by topic after download if needed.
Finance/economics subset: works whose primary_topic.field.id is 20 (Economics, Econometrics and Finance) or
subfield ids 2002 (Economics and Econometrics), 2003 (Finance), 1402 (Accounting), 1403 (Business and International Management).
"""

import zlib
from pathlib import Path

from ofd import http

BASE = "https://openalex.s3.amazonaws.com"
ENTITIES = ["topics", "funders", "publishers", "institutions", "sources", "awards", "authors", "works"]
SAMPLE_ENTITIES = ["topics", "funders", "publishers"]


def _keys(entity):
    """Partition keys for an entity from the manifest (url -> key)."""
    m = http.get_json("%s/data/jsonl/%s/manifest.json" % (BASE, entity), timeout=120)
    return [(f["url"].replace("s3://openalex/", ""), f["meta"]["record_count"], f["meta"]["content_length"]) for f in m["files"]]


def _partial_gunzip(raw):
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        text = d.decompress(raw)
    except zlib.error:
        text = b""
    lines = text.split(b"\n")
    return b"\n".join(lines[:-1]) + b"\n"  # drop the possibly cut last line


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    n = 0
    files = []
    notes = []
    for ent in ENTITIES if limit is None else SAMPLE_ENTITIES + ["works"]:
        keys = _keys(ent)
        notes.append("%s: %d files, %d records, %.1f GB gz" % (ent, len(keys), sum(k[1] for k in keys), sum(k[2] for k in keys) / 1e9))
        if limit is not None:
            keys = keys[-1:] if ent == "works" else keys[:1]
        for key, rec, size in keys:
            if limit is not None:
                raw = http.get("%s/%s" % (BASE, key), max_bytes=4_000_000 if ent == "works" else 1_500_000).content
                body = _partial_gunzip(raw)
                lines = body.split(b"\n")[: max(limit, 1) + 1]
                dest = out_dir / ent / "sample.jsonl"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"\n".join(l for l in lines if l) + b"\n")
                n += len([l for l in lines if l])
            else:
                dest = out_dir / key.replace("data/jsonl/", "")
                if dest.exists():
                    continue
                http.download("%s/%s" % (BASE, key), dest, timeout=600)
                n += rec
            files.append(str(dest))
    return {"files": files[:20], "records": n, "notes": "; ".join(notes)}

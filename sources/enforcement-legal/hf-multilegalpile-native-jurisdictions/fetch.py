"""Fetch hf-multilegalpile-native-jurisdictions: the native part of MultiLegalPile (joelniklaus/Multi_Legal_Pile).

The Hugging Face repo holds 33 files data/<lang>/<type>/<jurisdiction>_<source>.jsonl.xz (one JSON object per
line: type, language, jurisdiction, text, ...). Hosted on the Hub as plain LFS files, no login, no gating.
  https://huggingface.co/datasets/joelniklaus/Multi_Legal_Pile/resolve/main/data/<lang>/<type>/<file>.jsonl.xz
The loading script in the repo (Multi_Legal_Pile.py) does no more than stream these files, so this fetcher reads them
directly (an xz stream can be decoded from its first bytes, so a prefix is a valid sample).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N files (one per jurisdiction family first), first SAMPLE_BYTES of each, decoded to
                sample/<name>.jsonl (only complete lines kept)
  limit=None -> every file except the SKIP list in full (about 5 GB of xz), resumable: finished files are skipped
"""

import json
import lzma
from pathlib import Path

from ofd import http

REPO = "joelniklaus/Multi_Legal_Pile"
TREE = "https://huggingface.co/api/datasets/%s/tree/main?recursive=true" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/%s"
# Brazilian first-instance rulings (CJPG, CRETA) are mostly individual consumers' debt, possession and eviction
# cases against banks and landlords: records about private individuals, left out of this source (guide: privacy).
SKIP = ("brazil_cjpg_", "brazil_creta")
SAMPLE_BYTES = 400_000
MAX_DECODED = 2_000_000  # cap per sample file so a repetitive prefix cannot balloon
# sample order: one file per jurisdiction family, largest financial relevance first
SAMPLE_ORDER = [
    "data/cs/caselaw/czechia_supreme_court.jsonl.xz",
    "data/ro/legislation/romania_marcell.jsonl.xz",
    "data/da/legislation/denmark_ddsc.jsonl.xz",
    "data/fr/caselaw/belgium_jurportal.jsonl.xz",
    "data/nl/legislation/belgium_ejustice.jsonl.xz",
    "data/fr/caselaw/luxembourg_judoc.jsonl.xz",
]


def _listing():
    tree = http.get_json(TREE)
    return [
        (t["path"], int((t.get("lfs") or {}).get("size") or t.get("size") or 0))
        for t in tree
        if t.get("type") == "file" and t["path"].startswith("data/") and t["path"].endswith(".jsonl.xz")
    ]


def _decode_prefix(raw):
    """Decode as much of a truncated xz stream as possible; return complete JSON lines."""
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    out = b""
    try:
        out = dec.decompress(raw, max_length=MAX_DECODED)
    except lzma.LZMAError:
        pass
    lines = out.split(b"\n")[:-1]  # the last line is cut mid-record
    return [ln for ln in lines if ln.strip()]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    listing = _listing()
    (out_dir / "listing.json").write_text(json.dumps(listing), encoding="utf-8")
    sizes = dict(listing)
    files, records, total = [str(out_dir / "listing.json")], 0, 0
    if limit is None:
        for path, size in sorted(listing):
            if any(k in path for k in SKIP):
                continue
            dest = out_dir / path
            if dest.exists() and dest.stat().st_size == size:
                continue  # resumable
            dest.parent.mkdir(parents=True, exist_ok=True)
            http.download(RESOLVE % (REPO, path), dest, retries=2)
            files.append(str(dest))
            total += size
        return {
            "files": files,
            "records": 0,
            "notes": "full run: %d xz files, %.1f GB; records not counted (decode with lzma, one JSON object per line)"
            % (len(listing), total / 1e9),
        }
    order = [p for p in SAMPLE_ORDER if p in sizes] + [p for p, _ in sorted(listing) if p not in SAMPLE_ORDER]
    (out_dir / "sample").mkdir(exist_ok=True)
    for path in order[:limit]:
        raw = http.get(RESOLVE % (REPO, path), max_bytes=SAMPLE_BYTES).content
        lines = _decode_prefix(raw)
        dest = out_dir / "sample" / (path[len("data/") :].replace("/", "_").replace(".jsonl.xz", ".jsonl"))
        dest.write_bytes(b"\n".join(lines) + b"\n")
        files.append(str(dest))
        records += len(lines)
    return {
        "files": files,
        "records": records,
        "notes": "first %d bytes of %d xz files decoded to complete JSON lines" % (SAMPLE_BYTES, min(limit, len(order))),
    }

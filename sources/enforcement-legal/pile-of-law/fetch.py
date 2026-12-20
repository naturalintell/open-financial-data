"""Fetch pile-of-law: Pile of Law (Henderson et al. 2022), a 256 GB English legal and administrative corpus on Hugging Face.

Files: data/{train,validation}.<subset>[.N].jsonl.xz (122 files, ~44 GB compressed, ~256 GB of text) with fields
text, created_timestamp, downloaded_timestamp, url. Subsets include courtlisteneropinions, courtlistenerdocketentries,
atticus_contracts, edgar, bva, uspto_oab, congressional_hearings, state_code, oig, nlrb_decisions, cfr, federal_register,
eurlex, taxrulings, cfpb_cc, ... The listing comes from the keyless Hub API (https://huggingface.co/api/datasets/pile-of-law/pile-of-law?blobs=true).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ~N records of the small cfpb_cc subset, decoded from the first 2 MB of the .xz via Range
                (needs no full download); also writes the file listing with sizes (manifest.json)
  limit=None -> every data file (resumable download; ~44 GB) plus manifest.json. Decode with `xz -dc` or Python lzma.
"""

import json
import lzma
from pathlib import Path

from ofd import http

REPO = "pile-of-law/pile-of-law"
API = "https://huggingface.co/api/datasets/%s" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
SAMPLE_FILE = "data/train.cfpb_cc.jsonl.xz"


def _manifest():
    d = http.get_json(API, params={"blobs": "true"})
    return [{"file": s["rfilename"], "bytes": s.get("size")} for s in d.get("siblings", []) if s["rfilename"].startswith("data/")]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    man = _manifest()
    mpath = out_dir / "manifest.json"
    mpath.write_text(json.dumps(man, indent=1))
    files = [str(mpath)]
    if limit is not None:
        raw = http.get(RESOLVE + SAMPLE_FILE, max_bytes=2_000_000).content
        dec = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
        text = dec.decompress(raw).decode("utf-8", errors="ignore")
        lines = text.split("\n")[:-1]  # drop the possibly truncated last line
        lines = lines[:limit]
        dest = out_dir / "train.cfpb_cc.sample.jsonl"
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        return {
            "files": files,
            "records": len(lines),
            "notes": "decoded from first 2 MB of %s; manifest lists %d files, %.1f GB compressed"
            % (SAMPLE_FILE, len(man), sum(m["bytes"] or 0 for m in man) / 1e9),
        }
    for m in man:
        dest = out_dir / m["file"]
        if not dest.exists():
            http.download(RESOLVE + m["file"], dest)
        files.append(str(dest))
    return {"files": files, "records": None, "notes": "%d files downloaded" % len(man)}

"""Fetch vaquill-open-india-law-legislation-regulations: the legislation and regulations configs of vaquill/open-india-law (Hugging Face, gated "auto", CC BY 4.0).

The dataset has three configs: judgments (26 courts, 54 GB: NOT fetched here, the High Court and Supreme Court judgments are
already catalogued from the AWS open-data buckets), legislation (central Act texts plus 30+ states and union territories, in_<region>_legislation.parquet)
and regulations (RBI, SEBI, IRDAI, MCA, CBIC, DFS, DGFT, state GST, TRAI, CPCB, MoEFCC, Law Commission: in_<body>_regulations.parquet).
Gated "auto": a Hugging Face account must accept the terms on the dataset page; HF_TOKEN is then sent as a Bearer header.
Parquet is saved raw; parsing is a later stage.

fetch(out_dir, limit=None)
  limit=N    -> the first 6 MB of N parquet files (finance regulators first) plus listing.json; a truncated parquet is unreadable,
                the sample only proves access and sizes
  limit=None -> every *_legislation.parquet and *_regulations.parquet (about 0.45 GB), resumable
"""

import json
from pathlib import Path

from ofd import config, http

DS = "vaquill/open-india-law"
FIRST = ["in_rbi_regulations", "in_sebi_regulations", "in_irdai_regulations", "in_mca_regulations", "in_central_legislation"]


def fetch(out_dir, limit=None):
    token = config.require("HF_TOKEN", "Hugging Face read token for an account that accepted the dataset terms (see manual_setup.steps)")
    hdr = {"Authorization": "Bearer " + token}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = http.get_json("https://huggingface.co/api/datasets/%s" % DS, params={"blobs": "true"}, headers=hdr)
    parts = [s for s in info["siblings"] if s["rfilename"].endswith(("_legislation.parquet", "_regulations.parquet"))]
    parts.sort(key=lambda s: (s["rfilename"][:-8] not in FIRST, s["rfilename"]))
    (out_dir / "listing.json").write_text(json.dumps([{"path": s["rfilename"], "size": s.get("size")} for s in parts]))
    files = [str(out_dir / "listing.json")]
    chosen = parts[:limit] if limit is not None else parts
    for s in chosen:
        dest = out_dir / s["rfilename"]
        if dest.exists():
            continue
        http.download(
            "https://huggingface.co/datasets/%s/resolve/main/%s" % (DS, s["rfilename"]),
            dest,
            headers=hdr,
            max_bytes=6_000_000 if limit is not None else None,
            timeout=900,
        )
        files.append(str(dest))
    return {
        "files": files[:100],
        "records": len(chosen),
        "notes": "%d legislation/regulations parquet files, %.2f GB" % (len(parts), sum(s.get("size") or 0 for s in parts) / 1e9),
    }

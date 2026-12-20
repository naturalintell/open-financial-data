"""Fetch rbi-regulatory-archive-hf: imsovikde/rbi-regulatory-archive-1991-2026 (Hugging Face, gated "auto", CC0).

88k Reserve Bank of India PDFs mirrored from rbi.org.in, grouped by category and year:
  Circulars/<year>/ (11,690)  Notifications/ (10,555)  Master-Circulars/ (1,013)  Draft-Notifications-Guidelines/ (552)
  Press-Releases/ (64,266)    Master-Directions/ (402, already held by rbi-master-directions: skipped)
RBI's own rbidocs.rbi.org.in serves an HTML bot page instead of the PDF to non-browser clients, so this mirror is the practical bulk route.
Gated "auto": a Hugging Face account must accept the terms on the dataset page; HF_TOKEN is sent as a Bearer header.

fetch(out_dir, limit=None)
  limit=N    -> N PDFs spread over Circulars, Notifications and Master-Circulars (evenly spaced in the sorted listing) plus listing.json
  limit=None -> every PDF of the five categories above (about 21 GB), resumable (existing files skipped), plus data/manifest.csv
"""

import json
from pathlib import Path
from urllib.parse import quote

from ofd import config, http

DS = "imsovikde/rbi-regulatory-archive-1991-2026"
CATEGORIES = ["Circulars", "Notifications", "Master-Circulars", "Draft-Notifications-Guidelines", "Press-Releases"]
SAMPLE_CATEGORIES = ["Circulars", "Notifications", "Master-Circulars"]


def fetch(out_dir, limit=None):
    token = config.require("HF_TOKEN", "Hugging Face read token for an account that accepted the dataset terms (see manual_setup.steps)")
    hdr = {"Authorization": "Bearer " + token}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = http.get_json("https://huggingface.co/api/datasets/%s" % DS, params={"blobs": "true"}, headers=hdr)
    pdfs = sorted(((s["rfilename"], s.get("size") or 0) for s in info["siblings"] if s["rfilename"].lower().endswith(".pdf")))
    listing = [p for p in pdfs if p[0].split("/")[0] in CATEGORIES]
    (out_dir / "listing.json").write_text(json.dumps([{"path": p, "size": s} for p, s in listing]))
    files = [str(out_dir / "listing.json")]
    chosen = listing
    if limit is not None:
        pool = [p for p in listing if p[0].split("/")[0] in SAMPLE_CATEGORIES]
        step = max(1, len(pool) // max(1, limit))
        chosen = pool[step // 2 :: step][:limit]
    for path, _ in chosen:
        dest = out_dir / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            http.download("https://huggingface.co/datasets/%s/resolve/main/%s" % (DS, quote(path)), dest, headers=hdr, timeout=300)
        files.append(str(dest))
    if limit is None:
        manifest = out_dir / "data" / "manifest.csv"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        if not manifest.exists():
            http.download("https://huggingface.co/datasets/%s/resolve/main/data/manifest.csv" % DS, manifest, headers=hdr, timeout=300)
    return {
        "files": files[:200],
        "records": len(chosen),
        "notes": "%d PDFs in the five categories, %.1f GB" % (len(listing), sum(s for _, s in listing) / 1e9),
    }

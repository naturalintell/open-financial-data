"""Fetch open-source-asset-pricing: Chen and Zimmermann's Open Source Asset Pricing (CrossSection) dataset.

200+ published cross-sectional stock return predictors: firm-level signal panels, long-short and decile
portfolio returns (monthly and daily), signal documentation. Hosted on Hugging Face as a CC-BY-4.0 dataset
(OpenSourceAP/CrossSection). Files are parquet (binary): saved as-is, parsing is a later stage.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest files in the repository (docs, summaries, small portfolio sets)
  limit=None -> every file in the repository (about 6.7 GB; resumable, existing files skipped)
"""

from pathlib import Path
from urllib.parse import quote

from ofd import http

REPO = "OpenSourceAP/CrossSection"
TREE = "https://huggingface.co/api/datasets/%s/tree/main?recursive=true" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = [t for t in http.get_json(TREE) if t.get("type") == "file"]
    tree.sort(key=lambda t: t.get("size") or 0)
    if limit is not None:
        tree = tree[:limit]
    files, nbytes = [], 0
    for t in tree:
        dest = out_dir / t["path"]
        if not dest.exists() or dest.stat().st_size != t.get("size"):
            http.download(RESOLVE + quote(t["path"]), dest, timeout=600)
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files[:30], "records": len(files), "notes": "%d files, %d bytes" % (len(files), nbytes)}

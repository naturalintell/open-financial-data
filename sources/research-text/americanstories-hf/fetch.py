"""Fetch americanstories-hf: AmericanStories (Dell et al., Harvard), article-level OCR text of Chronicling America newspapers, 1774-1963.

Hugging Face dataset dell-research-harvard/AmericanStories: one tar.gz per year (faro_<year>.tar.gz) holding one JSON per
newspaper page with 'full articles' (headline, article text, byline), bounding boxes and scan ids. CC BY 4.0.
The Library of Congress site itself (chroniclingamerica.loc.gov / loc.gov) sits behind a Cloudflare challenge, so this mirror
is the practical route.

fetch(out_dir, limit=None)
  limit=N    -> the N smallest year archives (early years, a few hundred KB each), whole files
  limit=None -> every year archive, about 340 GB (resumable: existing files are skipped); optional env-free, no token needed
"""

from pathlib import Path

from ofd import http

API = "https://huggingface.co/api/datasets/dell-research-harvard/AmericanStories/tree/main"
RESOLVE = "https://huggingface.co/datasets/dell-research-harvard/AmericanStories/resolve/main/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = http.get_json(API)
    items = sorted((x for x in tree if x["path"].endswith(".tar.gz")), key=lambda x: x["path"])
    if limit is not None:
        items = sorted(items, key=lambda x: x["size"])[:limit]
    files, nbytes = [], 0
    for x in items:
        dest = out_dir / x["path"]
        if not dest.exists():
            http.download(RESOLVE + x["path"], dest, timeout=600)
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d year archives, %d bytes" % (len(files), nbytes)}

"""Fetch common-pile-books-scholarly: the book and scholarly components of the Common Pile v0.1 (openly licensed and
public-domain text, EleutherAI / Univ. of Toronto / Vector / Hugging Face) on Hugging Face.

Components fetched (all keyless, not gated, JSON lines gzip):
  common-pile/doab                  12.5 GB  CC BY / CC BY-SA open-access books converted to text (474k documents)
  common-pile/pre_1929_books        73.8 GB  US books before 1929 from HathiTrust/Internet Archive OCR (137k)
  common-pile/library_of_congress   ~21 GB   Library of Congress digitised public-domain books
  common-pile/project_gutenberg     ~13 GB   Project Gutenberg
  common-pile/arxiv_papers          ~8.6 GB  arXiv papers (CC BY and similar)
The fetcher lists each repo through the Hub tree API and downloads the .jsonl.gz / .json.gz files.
fetch(out_dir, limit=None)
  limit=N    -> sample: first 4 MB of the first doab shard via HTTP Range, decompressed, first N documents kept
  limit=None -> every file of the five components (~130 GB gzip), resumable (finished files skipped)
Each line: {"id", "text", "source", "added", "created", "metadata": {"license", ...}}; economics/finance/law share is
not labelled, see source.json.
"""

import zlib
from pathlib import Path

from ofd import http

COMPONENTS = ["doab", "pre_1929_books", "library_of_congress", "project_gutenberg", "arxiv_papers"]
HUB = "https://huggingface.co/api/datasets/common-pile/%s/tree/main"
RESOLVE = "https://huggingface.co/datasets/common-pile/%s/resolve/main/%s"


def _list(repo, path=""):
    url = HUB % repo + ("/" + path if path else "")
    for e in http.get_json(url):
        if e["type"] == "directory":
            yield from _list(repo, e["path"])
        elif e["path"].endswith((".jsonl.gz", ".json.gz")):
            yield e["path"], e["size"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        files = []
        for repo in COMPONENTS:
            for path, size in _list(repo):
                dest = out_dir / repo / path
                if not dest.exists():
                    http.download(RESOLVE % (repo, path), str(dest), timeout=900)
                files.append(str(dest))
        return {"files": files, "records": None, "notes": "%d files from %d components" % (len(files), len(COMPONENTS))}
    first = next(iter(_list("doab")))[0]
    raw = http.get(RESOLVE % ("doab", first), max_bytes=4_000_000).content
    text = zlib.decompressobj(31).decompress(raw).decode("utf-8", errors="replace")
    lines = [ln for ln in text.split("\n")[:-1] if ln.startswith("{")][:limit]
    out = out_dir / "doab-sample.jsonl"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"files": [str(out)], "records": len(lines), "notes": "sample of common-pile/doab %s" % first}

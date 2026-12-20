"""Fetch thailand-royal-gazette-ratchakitcha: Open Law Data Thailand's OCR'd Royal Gazette on Hugging Face.

open-law-data-thailand/soc-ratchakitcha (CC BY 4.0): every issue of the Royal Gazette (Ratchakitcha) as monthly JSONL files:
  meta/<year>/<year>-<mm>.jsonl                      title, section, publish date, source PDF url (1884-present)
  ocr/openlawdata-ocr/<year>/<year>-<mm>.jsonl       full OCR/text-layer text per announcement (2002-present, ~10.5 GB)
  taxonomy/openlawdata-taxonomy/<year>/...jsonl      topic labels per announcement (tax, bankruptcy, securities, banking...)
  ocr/iapp/...                                       an alternative OCR of 2011-2025 (NOT fetched: same documents)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N monthly files spread over 2002-present; the first 1.5 MB of each OCR file and the first
                0.5 MB of the matching taxonomy file (same URLs and parsing as the full run, truncated by Range)
  limit=None -> every ocr/openlawdata-ocr and taxonomy file (resumable: existing files are skipped; ~11.7 GB)
"""

from pathlib import Path

from ofd import http
from ofd.kit import huggingface

DS = "open-law-data-thailand/soc-ratchakitcha"
PREFIXES = ["ocr/openlawdata-ocr", "taxonomy/openlawdata-taxonomy"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    trees = {p: sorted(huggingface.list_files(DS, p), key=lambda x: x["path"]) for p in PREFIXES}
    ocr = [x for x in trees[PREFIXES[0]] if x["path"].endswith(".jsonl")]
    tax = {x["path"].split("/")[-1]: x for x in trees[PREFIXES[1]] if x["path"].endswith(".jsonl")}
    if limit is not None:
        n = max(1, limit)
        step = max(1, len(ocr) // n)
        ocr = ocr[step // 2 :: step][:n]
    n_rows = 0
    for x in ocr:
        name = x["path"].split("/")[-1]
        jobs = [(x["path"], 1_500_000 if limit is not None else None)]
        if name in tax:
            jobs.append((tax[name]["path"], 500_000 if limit is not None else None))
        for path, cap in jobs:
            dest = out_dir / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                http.download(huggingface.resolve_url(DS, path), dest, max_bytes=cap)
            files.append(str(dest))
            if path.startswith("ocr/") and limit is not None:
                n_rows += sum(1 for line in dest.read_text(encoding="utf-8", errors="ignore").splitlines()[:-1] if line.startswith("{"))
    return {
        "files": files[:400],
        "records": n_rows if limit is not None else len(files),
        "notes": "%d OCR monthly files listed in the repo (%.1f GB)"
        % (len(trees[PREFIXES[0]]), sum(x["size"] for x in trees[PREFIXES[0]]) / 1e9),
    }

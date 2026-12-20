"""Fetch brazil-diario-oficial-da-uniao: Diario Oficial da Uniao (DOU), Brazil's federal gazette, article text.

Keyless route used here: the Hugging Face dataset gerson-vfs/dou-brazil-dataset, which holds the DOU article text as CSV
(columns id, title, summary, text; text is HTML) under default/train/<year>.csv. At the time of writing only 2024 is there (2.14 GB,
all three sections). Files are listed through the Hugging Face tree API so later years are picked up when added.

Official routes that need a person (see source.json manual_setup, not used by this fetcher): INLABS free account for the last four months
of XML, and the Imprensa Nacional open-data monthly zips for 2002 onwards.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N megabytes of the newest year's CSV (the file ends mid-row, which is fine for a sample)
  limit=None -> every CSV listed in the dataset (resumable: the download helper resumes partial files)
"""

from pathlib import Path

from ofd import http

REPO = "gerson-vfs/dou-brazil-dataset"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/default/train" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = [e for e in http.get_json(TREE) if e.get("type") == "file" and e["path"].endswith(".csv")]
    entries.sort(key=lambda e: e["path"], reverse=True)
    if limit is not None:
        entries = entries[:1]
    files, nbytes = [], 0
    for e in entries:
        dest = out_dir / Path(e["path"]).name
        cap = limit * 1_000_000 if limit is not None else None
        if not dest.exists() or (cap and dest.stat().st_size < cap):
            http.download(RESOLVE + e["path"], dest, max_bytes=cap)
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d CSV file(s), %d bytes (sample is a prefix)" % (len(files), nbytes)}

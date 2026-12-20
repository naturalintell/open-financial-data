"""Fetch edgar-corpus-hf: EDGAR-CORPUS (10-K annual reports 1993-2020, split by Item) from Hugging Face.

Dataset eloukas/edgar-corpus (Apache-2.0): one JSON line per 10-K filing with keys filename, cik, year and
section_1 ... section_15 (Item 1 Business, 1A Risk Factors, 1B, 2 Properties, 3 Legal Proceedings, 7 MD&A, 7A, 8 Financial
Statements, ...). Files are <year>/{train,validate,test}.jsonl and are plain HTTPS downloads from the Hub (no token, no login).
The Hub tree API gives exact file sizes; the file list is read from there, nothing is hard-coded.

fetch(out_dir, limit=None)
  limit=N  -> sample: the first 4 MB of 1993/train.jsonl and of 2018/train.jsonl (cut at the last full line)
              (N is unused beyond forcing sample mode)
  limit=None -> every <year>/<split>.jsonl (84 files, 40.7 GB total per the Hub tree API), resumable.
Related Hub datasets with the same pattern are listed in leads (see hf-financial-nlp-datasets for a catalogue).
"""

from pathlib import Path

from ofd import http

REPO = "eloukas/edgar-corpus"
HUB = "https://huggingface.co"


def _tree():
    out = []
    root = http.get_json("%s/api/datasets/%s/tree/main" % (HUB, REPO))
    for e in root:
        if e["type"] == "directory":
            out += [x for x in http.get_json("%s/api/datasets/%s/tree/main/%s" % (HUB, REPO, e["path"])) if x["type"] == "file"]
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _tree()
    total = sum(f["size"] for f in files)
    n = 0
    got = []
    if limit is not None:
        pick = [f for f in files if f["path"] in ("1993/train.jsonl", "2018/train.jsonl")]
        for f in pick:
            raw = http.get("%s/datasets/%s/resolve/main/%s" % (HUB, REPO, f["path"]), max_bytes=4_000_000).content
            raw = raw[: raw.rfind(b"\n") + 1]
            dest = out_dir / f["path"].replace("/", "_")
            dest.write_bytes(raw)
            n += raw.count(b"\n")
            got.append(str(dest))
    else:
        for f in files:
            dest = out_dir / f["path"]
            if dest.exists():
                continue
            http.download("%s/datasets/%s/resolve/main/%s" % (HUB, REPO, f["path"]), dest, timeout=900)
            got.append(str(dest))
        n = len(got)
    return {"files": got, "records": n, "notes": "%d files, %.2f GB total in repo" % (len(files), total / 1e9)}

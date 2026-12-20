"""Fetch hf-geniacllm-hanrei-v2: Japanese court judgments (hanrei) as JSONL text chunks.

Hugging Face dataset geniacllm/hanrei_v2: 26 files <chunk>_<decade>.jsonl (about 75 MB each, 1.65 GB), each line
{"text": judgment text, "is_rejected": "False", "reason": "{}"}. The judgments come from the Japanese courts'
public judgment database (courts.go.jp). The sibling geniacllm/hanrei (CC0, 2.9M shorter rows) is the earlier cut.

fetch(out_dir, limit=None)
  limit=N    -> the first N MB (default scale: 5) of 0_2010.jsonl by HTTP Range, cut at the last full line
  limit=None -> all 26 files (1.65 GB), listing taken from the Hub API, resumable
"""

from pathlib import Path

from ofd import http

DS = "geniacllm/hanrei_v2"
BASE = "https://huggingface.co/datasets/%s/resolve/main/" % DS
API = "https://huggingface.co/api/datasets/%s" % DS


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        dest = out_dir / "0_2010.sample.jsonl"
        http.download(BASE + "0_2010.jsonl", dest, max_bytes=int(limit) * 1_000_000, resume=False)
        raw = dest.read_bytes()
        raw = raw[: raw.rfind(b"\n") + 1]
        dest.write_bytes(raw)
        return {"files": [str(dest)], "records": raw.count(b"\n"), "notes": "first %s MB of 0_2010.jsonl" % limit}
    info = http.get_json(API)
    names = sorted(s["rfilename"] for s in info["siblings"] if s["rfilename"].endswith(".jsonl"))
    files = []
    for name in names:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d JSONL files" % len(files)}

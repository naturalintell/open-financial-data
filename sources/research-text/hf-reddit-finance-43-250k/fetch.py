"""Fetch hf-reddit-finance-43-250k: top.jsonl (680 MB) of winddude/reddit_finance_43_250k on Hugging Face.

limit=N    -> first N MB of top.jsonl (Range download, cut back to the last full line)
limit=None -> the whole file, resumable
"""

from pathlib import Path

from ofd import http

URL = "https://huggingface.co/datasets/winddude/reddit_finance_43_250k/resolve/main/top.jsonl"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "top.jsonl"
    if limit is None:
        http.download(URL, dest)
    else:
        http.download(URL, dest, max_bytes=limit * 1_000_000)
        data = dest.read_bytes()
        dest.write_bytes(data[: data.rfind(b"\n") + 1])  # drop the cut final line
    n = dest.read_bytes().count(b"\n")
    return {"files": [str(dest)], "records": n, "notes": "each line is one post/top-comment pair from 43 finance subreddits"}

"""Fetch hf-numad-yuho-text-2014-2022: chapter excerpts of Japanese annual securities reports 2014-2022 (JSONL).

Hugging Face dataset numad/yuho-text-2014-2022 (apache-2.0), nine files yuho-<year>.jsonl (1.7 GB). Each line is one
text block of one filing: company_name, document_name, doc_id, sec_code, edinet_code, period_*, submit_date, JCN,
tag (XBRL TextBlock element: DescriptionOfBusiness, CompanyHistory, Governance, MD&A, R&D, policy...), text, url.

fetch(out_dir, limit=None)
  limit=N    -> the first N MB (default scale: 5) of yuho-2022.jsonl via an HTTP Range request
  limit=None -> all nine yearly files, resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/numad/yuho-text-2014-2022/resolve/main/"
YEARS = list(range(2014, 2023))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        dest = out_dir / "yuho-2022.sample.jsonl"
        http.download(BASE + "yuho-2022.jsonl", dest, max_bytes=int(limit) * 1_000_000, resume=False)
        # drop the final partial line so the sample is valid JSONL
        raw = dest.read_bytes()
        raw = raw[: raw.rfind(b"\n") + 1]
        dest.write_bytes(raw)
        return {"files": [str(dest)], "records": raw.count(b"\n"), "notes": "first %s MB of yuho-2022.jsonl" % limit}
    for y in YEARS:
        dest = out_dir / ("yuho-%d.jsonl" % y)
        if not dest.exists():
            http.download(BASE + dest.name, dest)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "9 yearly JSONL files"}

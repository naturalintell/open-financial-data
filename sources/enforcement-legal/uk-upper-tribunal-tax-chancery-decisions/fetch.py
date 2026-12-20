"""Fetch uk-upper-tribunal-tax-chancery-decisions: Upper Tribunal (Tax and Chancery Chamber) decisions on GOV.UK.

Listing: GOV.UK Search API (filter_format=tax_tribunal_decision, ~1,480 decisions, keyless).
Detail: GOV.UK Content API /api/content/<base_path> (title, neutral citation, hearing/decision dates, tribunal
metadata such as category and judges, body HTML and PDF attachment URLs). The decision text itself is the PDF attachment.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest N decisions (content JSON) and their PDF attachments
  limit=None -> all decisions, content JSON in decisions.jsonl and every PDF attachment (resumable; existing PDFs skipped)
"""

import json
from pathlib import Path

from ofd import http

SEARCH = "https://www.gov.uk/api/search.json"
CONTENT = "https://www.gov.uk/api/content"
KEEP = ("title", "description", "base_path", "document_type", "first_published_at", "public_updated_at", "details")


def _list(limit):
    out, start = [], 0
    while True:
        page = http.get_json(
            SEARCH,
            params={
                "filter_format": "tax_tribunal_decision",
                "count": 500,
                "start": start,
                "order": "-public_timestamp",
                "fields": "title,link,public_timestamp",
            },
        )
        rows = page.get("results") or []
        out.extend(rows)
        start += len(rows)
        if not rows or start >= page.get("total", 0) or (limit is not None and len(out) >= limit):
            return out[:limit] if limit is not None else out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    rows = _list(limit)
    meta_path = out_dir / "decisions.jsonl"
    done = set()
    if limit is None and meta_path.exists():
        done = {json.loads(l)["base_path"] for l in open(meta_path, encoding="utf-8") if l.strip()}
    mode = "a" if limit is None else "w"
    files, n, pdfs, errors = [str(meta_path)], 0, 0, 0
    with open(meta_path, mode, encoding="utf-8") as fh:
        for row in rows:
            link = row.get("link")
            if link in done:
                continue
            try:
                d = http.get_json(CONTENT + link)
            except http.FetchError:
                errors += 1
                continue
            rec = {k: d.get(k) for k in KEEP if k in d}
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
            for att in (d.get("details") or {}).get("attachments") or []:
                url = att.get("url") or ""
                if not url.lower().endswith(".pdf"):
                    continue
                dest = out_dir / "pdf" / (link.strip("/").split("/")[-1][:120] + "__" + url.rsplit("/", 1)[1][:60])
                if not dest.exists():
                    try:
                        http.download(url, dest, retries=2, max_bytes=8_000_000 if limit is not None else None)
                    except http.FetchError:
                        errors += 1
                        continue
                files.append(str(dest))
                pdfs += 1
    return {"files": files, "records": n, "notes": "%d PDFs, %d errors skipped" % (pdfs, errors)}

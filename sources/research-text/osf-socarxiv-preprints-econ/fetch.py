"""Fetch osf-socarxiv-preprints-econ: SocArXiv preprints tagged Economics, from the OSF API v2 (keyless).

  GET https://api.osf.io/v2/preprints/?filter[provider]=socarxiv&filter[subjects]=Economics&page[size]=100
returns one JSON:API record per preprint (title, abstract, DOI, tags, subject paths, licence, dates; about 3,400 in
all). Each record's primary_file relationship leads to the file record whose links.download is the PDF.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N records and the PDFs of the first 3 of them
  limit=None -> every Economics preprint (metadata pages and every primary-file PDF), resumable
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.osf.io/v2/preprints/"
PARAMS = {"filter[provider]": "socarxiv", "filter[subjects]": "Economics", "page[size]": 100, "sort": "-date_created"}


def pdf_url(rec):
    try:
        href = rec["relationships"]["primary_file"]["links"]["related"]["href"]
        f = http.get_json(href)
        return f["data"]["links"]["download"]
    except (KeyError, TypeError, http.FetchError):
        return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    meta = out_dir / "preprints.jsonl"
    seen, pdfs, url, params = 0, 0, API, PARAMS
    pdf_budget = 3 if limit is not None else None
    with open(meta, "w", encoding="utf-8") as fh:
        while url:
            page = http.get_json(url, params=params)
            params = None
            for rec in page["data"]:
                if limit is not None and seen >= limit:
                    url = None
                    break
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                seen += 1
                if pdf_budget is None or pdfs < pdf_budget:
                    dest = out_dir / "pdf" / (rec["id"] + ".pdf")
                    if not dest.exists():
                        link = pdf_url(rec)
                        if link:
                            try:
                                http.download(link, dest)
                            except http.FetchError:
                                continue
                    if dest.exists():
                        pdfs += 1
            else:
                url = page.get("links", {}).get("next")
    files = [str(meta)] + [str(p) for p in sorted((out_dir / "pdf").glob("*.pdf"))][:40]
    return {"files": files, "records": seen, "notes": "%d records, %d PDFs" % (seen, pdfs)}

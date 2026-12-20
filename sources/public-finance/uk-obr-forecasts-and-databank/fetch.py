"""Fetch uk-obr-forecasts-and-databank via the GOV.UK copies of OBR publications.

obr.uk serves its files from /download/ and /dlm_uploads/, which its robots.txt names in a (malformed) block, so
this fetcher does not touch obr.uk at all. GOV.UK carries the OBR's Economic and fiscal outlooks (EFO), Fiscal
risks and sustainability, Welfare trends and Forecast evaluation reports, annual reports and framework documents,
with their PDF/xlsx attachments on assets.publishing.service.gov.uk. Keyless Search + Content APIs.

  limit=N    -> sample mode: newest N documents (and their attachments)
  limit=None -> every OBR document on GOV.UK (about 66) and every pdf/xlsx/csv/ods attachment (resumable)
"""

import json
from pathlib import Path

from ofd import http

SEARCH = "https://www.gov.uk/api/search.json"
CONTENT = "https://www.gov.uk/api/content"
ORG = "office-for-budget-responsibility"
WANT_EXT = (".pdf", ".xlsx", ".xls", ".csv", ".ods")
SKIP_FORMATS = {"news_story", "press_release", "organisation", "about"}


def _list():
    out, start = [], 0
    while True:
        page = http.get_json(
            SEARCH,
            params={
                "filter_organisations": ORG,
                "count": 100,
                "start": start,
                "order": "-public_timestamp",
                "fields": "format,public_timestamp,title",
            },
        )
        rows = page.get("results") or []
        out.extend(rows)
        start += len(rows)
        if not rows or start >= page.get("total", 0):
            return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    docs_path = out_dir / "documents.jsonl"
    files, n, nfiles, errors = [str(docs_path)], 0, 0, 0
    with open(docs_path, "w", encoding="utf-8") as fh:
        for row in _list():
            if row.get("format") in SKIP_FORMATS:
                continue
            if limit is not None and n >= limit:
                break
            link = row.get("_id") or row.get("link")
            try:
                doc = http.get_json(CONTENT + link)
            except Exception:
                errors += 1
                continue
            details = doc.get("details") or {}
            atts = []
            for att in details.get("attachments") or []:
                url = att.get("url") or ""
                if not url.lower().endswith(WANT_EXT):
                    continue
                dest = out_dir / "files" / (str(att.get("id", "x")) + "_" + url.rsplit("/", 1)[-1])
                if not (dest.exists() and dest.stat().st_size > 0):
                    try:
                        http.download(url, str(dest), max_bytes=60_000_000)
                        nfiles += 1
                    except Exception:
                        errors += 1
                        continue
                files.append(str(dest))
                atts.append({"title": att.get("title"), "file": dest.name})
            rec = {
                "base_path": link,
                "title": doc.get("title"),
                "document_type": doc.get("document_type"),
                "first_published_at": doc.get("first_published_at"),
                "public_updated_at": doc.get("public_updated_at"),
                "description": doc.get("description"),
                "body": details.get("body"),
                "attachments": atts,
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    return {"files": files, "records": n, "notes": "%d attachments downloaded, %d errors" % (nfiles, errors)}

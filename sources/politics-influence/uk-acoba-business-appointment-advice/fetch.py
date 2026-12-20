"""Fetch uk-acoba-business-appointment-advice: UK Advisory Committee on Business Appointments (ACOBA) advice on former ministers and senior officials taking private-sector jobs.

The "revolving door" register: each page names the former Minister / civil servant / special adviser, the government role they left,
the new employer (banks, asset managers, consultancies, lobbyists) and the conditions ACOBA imposed. Published on GOV.UK under the
Open Government Licence; read through the keyless GOV.UK Search API (listing) and Content API (full page body):
  https://www.gov.uk/api/search.json?filter_organisations=advisory-committee-on-business-appointments&count=100&start=N
  https://www.gov.uk/api/content/<base_path>

fetch(out_dir, limit=None)
  limit=N    -> N most recent items from the search listing, each with its full content-API record
  limit=None -> every item, newest first (resumable: items already in advice.jsonl are skipped)
"""

import json
from pathlib import Path

from ofd import http

SEARCH = "https://www.gov.uk/api/search.json"
CONTENT = "https://www.gov.uk/api/content"
ORG = "advisory-committee-on-business-appointments"
FIELDS = ["title", "link", "public_timestamp", "format", "description", "organisations"]


def _listing(limit):
    items, start = [], 0
    while True:
        size = 100 if limit is None else min(100, limit - len(items))
        url = SEARCH + "?filter_organisations=%s&count=%d&start=%d&order=-public_timestamp&%s" % (
            ORG,
            size,
            start,
            "&".join("fields=" + f for f in FIELDS),
        )
        d = http.get_json(url)
        rows = d.get("results") or []
        items.extend(rows)
        start += len(rows)
        if not rows or start >= int(d.get("total") or 0) or (limit is not None and len(items) >= limit):
            return items[:limit] if limit else items


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "advice.jsonl"
    seen = set()
    if limit is None and dest.exists():
        for line in dest.read_text(encoding="utf-8").splitlines():
            try:
                seen.add(json.loads(line)["search"]["link"])
            except (ValueError, KeyError):
                pass
    items = _listing(limit)
    n = 0
    with open(dest, "a" if limit is None else "w", encoding="utf-8") as fh:
        for it in items:
            link = it["link"]
            if link in seen:
                continue
            try:
                content = http.get_json(CONTENT + link)
            except http.FetchError as e:
                if e.status == 404:  # listing entries such as the organisation page itself have no content record
                    continue
                raise
            d = content.get("details") or {}
            rec = {
                "search": it,
                "title": content.get("title"),
                "description": content.get("description"),
                "document_type": content.get("document_type"),
                "first_published_at": content.get("first_published_at"),
                "public_updated_at": content.get("public_updated_at"),
                "body_html": d.get("body"),
                "attachments": [
                    {"title": a.get("title"), "url": a.get("url")} for a in (d.get("attachments") or []) if isinstance(a, dict)
                ],
                "tags": d.get("tags"),
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    return {"files": [str(dest)], "records": n, "notes": "%d ACOBA pages (listing had %d)" % (n, len(items))}

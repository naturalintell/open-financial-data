"""Fetch uk-ministerial-meetings-gifts-hospitality: UK ministers' and permanent secretaries' external meetings,
gifts, hospitality and overseas travel, as published quarterly by every department on GOV.UK.

Departments publish these as 'transparency' documents titled 'Ministerial gifts, hospitality, travel and
external meetings: <period>' (plus 'Permanent secretaries' ...'), each with CSV/XLSX/ODS attachments listing the
date, minister, the organisations met (lobbyists, banks, trade bodies) and the purpose.

  limit=N    -> sample mode: the N newest matching publications and their attachments
  limit=None -> every matching publication, one year at a time (resumable by skipping existing files)
"""

import datetime
import json
import re
from pathlib import Path

from ofd import http

SEARCH = "https://www.gov.uk/api/search.json"
CONTENT = "https://www.gov.uk/api/content"
TITLE = re.compile(
    r"(?i)(gifts|meetings).*(hospitality|meetings)|hospitality, travel|permanent secretar.*(meetings|hospitality)|ministerial transparency return"
)
WANT_EXT = (".csv", ".xlsx", ".xls", ".ods")
START_YEAR = 2010


def _list_year(year):
    out, start = [], 0
    while True:
        page = http.get_json(
            SEARCH,
            params={
                "q": "ministerial gifts hospitality travel meetings",
                "filter_format": "transparency",
                "filter_public_timestamp": "from:%d-01-01,to:%d-12-31" % (year, year),
                "count": 500,
                "start": start,
                "order": "-public_timestamp",
                "fields": "title,public_timestamp",
            },
        )
        rows = page.get("results") or []
        out.extend(r for r in rows if TITLE.search(r.get("title", "")))
        start += len(rows)
        if not rows or start >= page.get("total", 0) or start >= 9500:
            return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    this_year = datetime.date.today().year
    index_path = out_dir / "publications.jsonl"
    files, n, nfiles, errors = [str(index_path)], 0, 0, 0
    with open(index_path, "a" if limit is None else "w", encoding="utf-8") as idx:
        for year in range(this_year, START_YEAR - 1, -1):
            for row in _list_year(year):
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "%d attachments, %d errors" % (nfiles, errors)}
                link = row.get("_id") or row.get("link")
                try:
                    doc = http.get_json(CONTENT + link)
                except Exception:
                    errors += 1
                    continue
                details = doc.get("details") or {}
                orgs = [o.get("title") for o in (doc.get("links", {}).get("organisations") or [])]
                atts = []
                for att in details.get("attachments") or []:
                    url = att.get("url") or ""
                    if not url.lower().endswith(WANT_EXT):
                        continue
                    dest = out_dir / "files" / (att.get("id", "x") + "_" + url.rsplit("/", 1)[-1])
                    if not (dest.exists() and dest.stat().st_size > 0):
                        try:
                            http.download(url, str(dest), max_bytes=20_000_000)
                            nfiles += 1
                        except Exception:
                            errors += 1
                            continue
                    files.append(str(dest))
                    atts.append({"title": att.get("title"), "file": dest.name})
                idx.write(
                    json.dumps(
                        {
                            "base_path": link,
                            "title": doc.get("title"),
                            "organisations": orgs,
                            "first_published_at": doc.get("first_published_at"),
                            "public_updated_at": doc.get("public_updated_at"),
                            "attachments": atts,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                n += 1
    return {"files": files, "records": n, "notes": "%d attachments, %d errors" % (nfiles, errors)}

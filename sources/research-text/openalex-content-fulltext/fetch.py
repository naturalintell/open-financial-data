"""Fetch openalex-content-fulltext: OpenAlex's cached full text (Grobid TEI XML and PDF) for open-access works, selected by topic.

Source: https://content.openalex.org/works/{work_id}.grobid-xml?api_key=KEY (also .pdf). Works with a copy carry
has_content.grobid_xml: true in the works API. Each download costs $0.01 of the daily API budget; a free key has $1/day (about 100 files).
Candidate works: GET https://api.openalex.org/works?filter=primary_topic.field.id:20|14,has_content.grobid_xml:true (fields 20 =
Economics, Econometrics and Finance, 14 = Business, Management and Accounting).

fetch(out_dir, limit=None)
  limit=N    -> sample: list N candidate works from the API and download their TEI XML (needs OPENALEX_API_KEY)
  limit=None -> every candidate work, resumable; at $0.01 each this is a paid job (see full_fetch_notes in source.json)
"""

import gzip
from pathlib import Path

from ofd import config, http

API = "https://api.openalex.org/works"
CONTENT = "https://content.openalex.org/works/%s.grobid-xml"
FILTER = "primary_topic.field.id:20|14,has_content.grobid_xml:true"


def fetch(out_dir, limit=None):
    key = config.require(
        "OPENALEX_API_KEY",
        "Free key (1 USD of usage per day): create an account at https://openalex.org/settings/api and copy the key; add OPENALEX_API_KEY=... to .env",
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, cursor, n = [], "*", 0
    while cursor and (limit is None or n < limit):
        page = http.get_json(
            API,
            params={
                "filter": FILTER,
                "per_page": min(100, limit or 100),
                "cursor": cursor,
                "select": "id,doi,title,publication_year",
                "api_key": key,
            },
        )
        for w in page["results"]:
            wid = w["id"].rsplit("/", 1)[-1]
            dest = out_dir / (wid + ".tei.xml")
            if not dest.exists():
                body = http.get(CONTENT % wid, params={"api_key": key}, timeout=120).content
                if body[:2] == b"\x1f\x8b":  # stored gzip-compressed: some clients hand it over undecoded
                    body = gzip.decompress(body)
                tmp = dest.with_name(dest.name + ".part")
                tmp.write_bytes(body)
                tmp.replace(dest)
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                break
        cursor = page["meta"].get("next_cursor")
    return {"files": files[:50], "records": n, "notes": "%d TEI XML files" % n}

"""Fetch openstax-textbooks: OpenStax finance, accounting, economics and business textbooks (CC BY).

  books/<slug>.json          book tree (title, licence, chapter structure) from the OpenStax archive
  pages/<slug>/<page>.json   one JSON document per page (HTML body of the section)

The book list comes from the OpenStax CMS API (all live books); only business/finance/economics/
accounting/statistics titles are kept (KEYS). OpenStax content is served by the same archive that
powers openstax.org (https://openstax.org/rex/release.json names the current archive version).

fetch(out_dir, limit=None)
  limit=N  -> sample: the first book, its first N pages
  limit=None -> every matching live book, every page. Resumable.
"""

import json
from pathlib import Path

from ofd import http

CMS = "https://openstax.org/apps/cms/api/v2/pages/"
KEYS = ("financ", "account", "econom", "business", "entrepreneur", "statistics", "management", "marketing", "invest")


def _pages(node, acc):
    for c in node.get("contents", []) or []:
        if "contents" in c:
            _pages(c, acc)
        else:
            acc.append(c["id"])
    return acc


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "books").mkdir(parents=True, exist_ok=True)
    rel = http.get_json("https://openstax.org/rex/release.json")
    archive = "https://openstax.org" + rel["archiveUrl"]
    books = http.get_json(CMS, params={"type": "books.Book", "fields": "slug,title,cnx_id,book_state", "limit": 200})["items"]
    chosen = [b for b in books if b.get("book_state") == "live" and b.get("cnx_id") and any(k in b["meta"]["slug"] for k in KEYS)]
    # prefer the finance/economics/accounting titles first
    chosen.sort(key=lambda b: 0 if any(k in b["meta"]["slug"] for k in ("financ", "account", "econom")) else 1)
    if limit is not None:
        chosen = chosen[:1]
    n_pages = 0
    for b in chosen:
        slug, uuid = b["meta"]["slug"], b["cnx_id"]
        ver = rel["books"].get(uuid, {}).get("defaultVersion")
        if not ver:
            continue
        bf = out_dir / "books" / (slug + ".json")
        if bf.exists():
            book = json.loads(bf.read_text(encoding="utf-8"))
        else:
            book = http.get_json("%s/contents/%s@%s.json" % (archive, uuid, ver))
            bf.write_text(json.dumps(book, ensure_ascii=False), encoding="utf-8")
        ids = _pages(book["tree"], [])
        for pid in ids[: limit if limit is not None else None]:
            pid = pid.split("@")[0]
            dest = out_dir / "pages" / slug / (pid + ".json")
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            page = http.get(("%s/contents/%s@%s:%s.json" % (archive, uuid, ver, pid))).content
            dest.write_bytes(page)
            n_pages += 1
    return {"files": [], "records": n_pages, "notes": "%d books, %d pages (archive %s)" % (len(chosen), n_pages, rel["archiveUrl"])}

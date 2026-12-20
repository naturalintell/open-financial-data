"""Fetch un-escap-repository: the UN ESCAP Repository (DSpace 7), publications and meeting documents of the UN Economic
and Social Commission for Asia and the Pacific: Economic and Social Survey of Asia and the Pacific, Asia-Pacific Trade and
Investment Report, working papers, policy briefs, evaluation reports, committee and commission session documents.

  API   https://repository.unescap.org/server/api/discover/search/objects?dsoType=ITEM&size=100&page=N
        &embed=bundles/bitstreams  -> item metadata plus every bitstream (robots.txt only disallows /search and admin paths)
  Text  .../server/api/core/bitstreams/{uuid}/content for the repository's own extracted TEXT bundle (plain .txt), which is
        what the full run stores; items without a TEXT bitstream fall back to the ORIGINAL PDF.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N items of the newest pages (sorted by accession date, newest first)
  limit=None -> every item (about 10,400), resumable: existing files are skipped; items.jsonl holds the metadata
"""

import json
from pathlib import Path

from ofd import http

API = "https://repository.unescap.org/server/api"
EMBED = "bundles/bitstreams"


def _page(p, size):
    return http.get_json(
        API + "/discover/search/objects",
        params={
            "dsoType": "ITEM",
            "size": size,
            "page": p,
            "sort": "dc.date.accessioned,desc",
            "embed": EMBED,
            "embed.size": ["bundles=8", "bundles/bitstreams=30"],
        },
        timeout=120,
    )


def _meta(it, key):
    return [v["value"] for v in it["metadata"].get(key, [])]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    size = 100 if limit is None else max(10, min(100, limit))
    files, n, nbytes, skipped = [], 0, 0, 0
    seen = set()
    meta_path = out_dir / "items.jsonl"
    meta = open(meta_path, "a", encoding="utf-8")
    p = 0
    while True:
        objs = _page(p, size)["_embedded"]["searchResult"]["_embedded"]["objects"]
        if not objs:
            break
        for o in objs:
            if limit is not None and n >= limit:
                break
            it = o["_embedded"]["indexableObject"]
            if it["uuid"] in seen:
                continue
            seen.add(it["uuid"])
            text_bs, orig_bs = None, None
            for b in it["_embedded"]["bundles"]["_embedded"]["bundles"]:
                for x in b["_embedded"]["bitstreams"]["_embedded"]["bitstreams"]:
                    if b["name"] == "TEXT" and (text_bs is None or x["sizeBytes"] > text_bs["sizeBytes"]):
                        text_bs = x
                    if b["name"] == "ORIGINAL" and orig_bs is None and x["name"].lower().endswith(".pdf"):
                        orig_bs = x
            bs, ext = (text_bs, "txt") if text_bs else (orig_bs, "pdf")
            row = {
                "uuid": it["uuid"],
                "handle": it.get("handle"),
                "title": it["name"],
                "type": _meta(it, "dc.type"),
                "language": _meta(it, "dc.language.iso"),
                "issued": _meta(it, "dc.date.issued"),
                "subject": _meta(it, "dc.subject"),
                "abstract": (_meta(it, "dc.description.abstract") or [""])[0],
                "file": None,
                "bytes": 0,
            }
            if bs is not None:
                dest = out_dir / "text" / ("%s.%s" % (it["uuid"], ext))
                try:
                    if not dest.exists():
                        http.download(bs["_links"]["content"]["href"], dest, max_bytes=8_000_000 if limit is not None else None)
                    row["file"], row["bytes"] = dest.name, dest.stat().st_size
                    nbytes += row["bytes"]
                    if len(files) < 25:
                        files.append(str(dest))
                except http.FetchError:
                    skipped += 1
            else:
                skipped += 1
            meta.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
        p += 1
        if (limit is not None and n >= limit) or len(objs) < size:
            break
    meta.close()
    return {
        "files": [str(meta_path)] + files,
        "records": n,
        "notes": "%d items, %.1f MB text/pdf, %d without a file" % (n, nbytes / 1e6, skipped),
    }

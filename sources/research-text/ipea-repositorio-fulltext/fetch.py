"""Fetch ipea-repositorio-fulltext: Ipea (Brazil, Instituto de Pesquisa Economica Aplicada) institutional repository, text layer of every document.

The repository (repositorio.ipea.gov.br) is DSpace 7. For each item the REST API (discover/search/objects with embedded bundles) lists
three bundles: ORIGINAL (the PDF), TEXT (DSpace's own pdftotext output, a .txt) and THUMBNAIL. This fetcher
saves the TEXT bitstreams, so no PDF parsing is needed, and one JSON line of metadata per item:

  text/<item-uuid>_<n>.txt     extracted full text (only TEXT bitstreams of at least MIN_TEXT bytes)
  meta.jsonl                   handle, title, date, language, document type, topics, ORIGINAL pdf url and size,
                               and `no_text_layer` when the PDF has no usable text (candidates for OCR)

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N items of the repository in accession order
  limit=None -> every item (about 19,500), resumable: items already in meta.jsonl are skipped
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://repositorio.ipea.gov.br/server/api"
PAGE = 10
MIN_TEXT = 500  # bytes; smaller TEXT files are scans with no text layer
EMBED = {"embed": ["bundles/bitstreams"], "embed.size": ["bundles=8", "bundles/bitstreams=40"]}


def _md(item, key):
    return [v.get("value") for v in item.get("metadata", {}).get(key, []) if v.get("value")]


def _page(page):
    url = BASE + "/discover/search/objects"
    qs = (
        "size=%d&page=%d&dsoType=ITEM&sort=dc.date.accessioned,ASC&embed=bundles/bitstreams"
        "&embed.size=bundles=8&embed.size=bundles/bitstreams=40" % (PAGE, page)
    )
    return http.get_json(url + "?" + qs, timeout=120)["_embedded"]["searchResult"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "meta.jsonl"
    done = set()
    if meta_path.exists():
        for line in meta_path.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["uuid"])
            except Exception:
                pass
    items = nbytes = no_text = restricted = 0
    page = 0
    files = []
    with open(meta_path, "a", encoding="utf-8") as meta:
        while True:
            sr = _page(page)
            objs = sr["_embedded"]["objects"]
            for o in objs:
                it = o["_embedded"]["indexableObject"]
                if it["uuid"] in done:
                    continue
                texts, orig = [], []
                for b in it["_embedded"]["bundles"]["_embedded"]["bundles"]:
                    for x in b["_embedded"]["bitstreams"]["_embedded"]["bitstreams"]:
                        if b["name"] == "TEXT" and x["sizeBytes"] >= MIN_TEXT:
                            texts.append(x)
                        elif b["name"] == "ORIGINAL":
                            orig.append(x)
                saved = 0
                for n, x in enumerate(texts):
                    dest = out_dir / "text" / ("%s_%d.txt" % (it["uuid"], n))
                    if not dest.exists():
                        try:
                            dest.write_bytes(http.get(x["_links"]["content"]["href"], timeout=120).content)
                        except http.FetchError as e:  # restricted bitstream
                            if e.status in (401, 403, 404):
                                restricted += 1
                                continue
                            raise
                    saved += dest.stat().st_size
                    files.append(str(dest))
                row = {
                    "uuid": it["uuid"],
                    "handle": it.get("handle"),
                    "title": it.get("name"),
                    "date": (_md(it, "dc.date.issued") or [None])[0],
                    "language": _md(it, "dc.language.iso"),
                    "doc_type": _md(it, "dc.type"),
                    "topics": _md(it, "dc.subject.keyword"),
                    "series": _md(it, "dc.title.alternative"),
                    "authors": _md(it, "dc.contributor.author"),
                    "abstract": (_md(it, "dc.description.abstract") or [None])[0],
                    "text_files": len(texts),
                    "text_bytes": saved,
                    "original": [{"name": x["name"], "bytes": x["sizeBytes"], "url": x["_links"]["content"]["href"]} for x in orig],
                    "no_text_layer": bool(orig) and not texts and not saved,
                }
                meta.write(json.dumps(row, ensure_ascii=False) + "\n")
                items += 1
                nbytes += saved
                no_text += row["no_text_layer"]
                if limit is not None and items >= limit:
                    break
            if (limit is not None and items >= limit) or page + 1 >= sr["page"]["totalPages"]:
                break
            page += 1
    return {
        "files": files[:50],
        "records": items,
        "notes": "%d items, %d text bytes, %d with no text layer, %d restricted text files skipped" % (items, nbytes, no_text, restricted),
    }

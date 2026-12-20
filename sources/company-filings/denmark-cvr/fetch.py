"""Fetch denmark-cvr: Danish annual reports and other publications filed with Erhvervsstyrelsen (CVR).

The keyless public Elasticsearch behind Virk's "Offentliggoerelser" service
(http://distribution.virk.dk/offentliggoerelser/_search, ~6.5M publications since 1995) lists every
annual report (regnskab) with the CVR number, period, publication time and links to the documents on
regnskaber.virk.dk (PDF, XML/XBRL and iXBRL .xhtml; pre-2013 filings are mostly TIFF scans, which are
listed in the metadata but not downloaded). The company master data (CVR register proper) is on
Datafordeler and needs a registered service user, so it is not fetched here.

Layout written by fetch():
  meta/YYYY-MM.jsonl   raw Elasticsearch hit _source, one per publication
  docs/<cvr>_<date>_<n>.<ext> the documents: xhtml (iXBRL full report) and xml (XBRL facts) when present,
                       the PDF unless an xhtml exists; TIFF skipped; files over 25 MB skipped (skipped.txt)
  months_done.txt      months whose metadata AND documents are complete (resume marker)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest publications and their documents
  limit=None -> every month window from 1995-01 to today, newest first: first the whole month's metadata
                (scroll, no downloads in between so the scroll cursor cannot expire), then its documents
                (resumable: finished months are skipped, existing document files are skipped)
"""

import datetime as dt
import gzip
import json
from pathlib import Path

from ofd import http

ES = "http://distribution.virk.dk/offentliggoerelser/_search"
SCROLL = "http://distribution.virk.dk/_search/scroll"
MAX_DOC = 25 * 1024 * 1024
PREF = {"application/xhtml+xml": 0, "application/xml": 1, "application/pdf": 2}
EXT = {"application/xhtml+xml": "xhtml", "application/xml": "xml", "application/pdf": "pdf"}


def _scroll(query, size):
    d = http.get_json(ES, params={"scroll": "2m", "size": size}, json_body=query, method="POST")
    while True:
        hits = d["hits"]["hits"]
        if not hits:
            return
        for h in hits:
            yield h["_source"]
        d = http.get_json(SCROLL, json_body={"scroll": "2m", "scroll_id": d["_scroll_id"]}, method="POST")


def _gunzip_in_place(dest):
    """regnskaber.virk.dk serves gzip bodies with Content-Encoding: gzip and http.download keeps them raw."""
    with open(dest, "rb") as fh:
        head = fh.read(2)
    if head == b"\x1f\x8b":
        raw = gzip.decompress(Path(dest).read_bytes())
        Path(dest).write_bytes(raw)


def _docs(src, out_dir, got, skipped):
    docs = sorted(src.get("dokumenter") or [], key=lambda x: PREF.get(x.get("dokumentMimeType"), 9))
    has_xhtml = any(d.get("dokumentMimeType") == "application/xhtml+xml" for d in docs)
    for i, doc in enumerate(docs):
        mime = doc.get("dokumentMimeType", "")
        if mime not in EXT or (mime == "application/pdf" and has_xhtml):
            continue  # TIFF scans need OCR (not fetched); the PDF duplicates the iXBRL report
        dest = (
            out_dir / "docs" / ("%s_%s_%d.%s" % (src.get("cvrNummer"), (src.get("offentliggoerelsesTidspunkt") or "")[:10], i, EXT[mime]))
        )
        if not dest.exists():
            try:
                res = http.download(doc["dokumentUrl"], dest, max_bytes=MAX_DOC)
                if res["truncated"]:  # too big: do not keep a cut-off file
                    dest.unlink()
                    skipped.append(doc["dokumentUrl"])
                    continue
                _gunzip_in_place(dest)
            except (http.FetchError, OSError, EOFError):
                if dest.exists():
                    dest.unlink()
                continue
        got.append(str(dest))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    files, got, skipped, n = [], [], [], 0
    if limit is not None:
        q = {"query": {"match_all": {}}, "sort": [{"offentliggoerelsesTidspunkt": "desc"}]}
        meta = out_dir / "meta" / "sample.jsonl"
        with open(meta, "w", encoding="utf-8") as fh:
            for src in _scroll(q, min(limit, 100)):
                fh.write(json.dumps(src, ensure_ascii=False) + "\n")
                _docs(src, out_dir, got, skipped)
                n += 1
                if n >= limit:
                    break
        return {"files": [str(meta)] + got[:19], "records": n, "notes": "%d publications, %d documents" % (n, len(got))}
    done_f = out_dir / "months_done.txt"
    done = set(done_f.read_text().split()) if done_f.exists() else set()
    this_month = dt.date.today().replace(day=1)
    day = this_month
    while day >= dt.date(1995, 1, 1):
        key = day.strftime("%Y-%m")
        nxt = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        meta = out_dir / "meta" / (key + ".jsonl")
        if key not in done or day == this_month:
            if not meta.exists() or day == this_month or meta.with_suffix(".tmp").exists():
                q = {"query": {"range": {"offentliggoerelsesTidspunkt": {"gte": day.isoformat(), "lt": nxt.isoformat()}}}}
                tmp = meta.with_suffix(".tmp")
                with open(tmp, "w", encoding="utf-8") as fh:
                    for src in _scroll(q, 1000):
                        fh.write(json.dumps(src, ensure_ascii=False) + "\n")
                tmp.rename(meta)
            with open(meta, encoding="utf-8") as fh:
                for line in fh:
                    _docs(json.loads(line), out_dir, got, skipped)
                    n += 1
            if day != this_month:
                with open(done_f, "a") as fh:
                    fh.write(key + "\n")
        files.append(str(meta))
        day = (day - dt.timedelta(days=1)).replace(day=1)
    if skipped:
        with open(out_dir / "skipped.txt", "a") as fh:
            fh.write("\n".join(skipped) + "\n")
    return {
        "files": files[:20],
        "records": n,
        "notes": "%d publications, %d documents, %d skipped as oversized" % (n, len(got), len(skipped)),
    }

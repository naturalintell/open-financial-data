"""Fetch world-bank-wds-documents-fulltext: World Bank Documents & Reports (WDS) metadata plus full plain text.

One record = one World Bank document (loan and financing agreements, project appraisal documents,
implementation status reports, procurement plans, audited financial statements, country economic
memoranda, policy research working papers, IEG evaluations, ...), ~549k in total. The Search API
(search.worldbank.org/api/v2/wds) lists metadata; nearly all entries have a ready-made plain-text
rendition (`txturl`) on documents.worldbank.org, which this fetcher downloads.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: list the first page of recent documents, download the text of the first N that have it
  limit=None -> list every year window (1000 rows per request, 100k skip cap per window) and download every
                txturl into out_dir/txt/<id>.txt, skipping files that already exist (resumable)
"""

import json
from pathlib import Path

from ofd import http

API = "https://search.worldbank.org/api/v2/wds"
FIELDS = "id,docty,majdocty,txturl,pdfurl,lang,docdt,display_title,count,repnb,projn,volnb,abstracts,entityids"
MAX_TXT = 5_000_000  # bytes per document text


def _windows(limit):
    if limit is not None:
        return [("2022-01-01", "2022-03-31")]
    out = [("1900-01-01", "1989-12-31")]
    out += [("%d-01-01" % y, "%d-12-31" % y) for y in range(1990, 2027)]
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "txt").mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "documents.jsonl"
    seen, n, texts, skipped = set(), 0, 0, 0
    mode = "a" if (limit is None and meta_path.exists()) else "w"
    if mode == "a":
        for line in open(meta_path, encoding="utf-8"):
            try:
                seen.add(json.loads(line)["id"])
            except Exception:
                pass
    done = False
    with open(meta_path, mode, encoding="utf-8") as fh:
        for strdate, enddate in _windows(limit):
            os_, total = 0, None
            while not done:
                rows = 1000 if limit is None else min(1000, max(limit * 3, 20))
                res = http.get_json(
                    API,
                    params={
                        "format": "json",
                        "rows": rows,
                        "os": os_,
                        "strdate": strdate,
                        "enddate": enddate,
                        "fl": FIELDS,
                        "srt": "docdt",
                        "order": "asc",
                    },
                )
                total = int(res.get("total") or 0)
                docs = [v for v in (res.get("documents") or {}).values() if isinstance(v, dict) and v.get("id")]
                for d in docs:
                    if d["id"] not in seen:
                        seen.add(d["id"])
                        fh.write(json.dumps(d, ensure_ascii=False) + "\n")
                        n += 1
                    t = d.get("txturl")
                    if t:
                        dest = out_dir / "txt" / ("%s.txt" % d["id"])
                        if not dest.exists():
                            try:
                                http.download(t.replace("http://", "https://"), dest, max_bytes=MAX_TXT)
                                texts += 1
                            except Exception:
                                skipped += 1
                        if limit is not None and texts >= limit:
                            done = True
                            break
                os_ += len(docs)
                if done or not docs or os_ >= min(total, 99000):
                    break
            if done:
                break
    files = [str(meta_path)] + sorted(str(p) for p in (out_dir / "txt").glob("*.txt"))
    return {
        "files": files,
        "records": n,
        "notes": "documents listed %d, text files downloaded %d, download failures %d" % (n, texts, skipped),
    }

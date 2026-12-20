"""Fetch australia-federal-register-of-legislation: Federal Register of Legislation (legislation.gov.au) OData API.

API: https://api.prod.legislation.gov.au/v1/  (keyless OData v4, $top max 500)
  /versions?$filter=isCurrent eq true and status eq 'InForce'   -> current in-force version of every title (Acts, legislative
                                                                   instruments, notifiable instruments, gazettes ...; about 51,700)
  /documents(titleId='..',start=..,retrospectiveStart=..,rectificationVersionNumber=0,type='Primary',uniqueTypeNumber=0,
             volumeNumber=0,format='Epub')                        -> authorised EPUB (zipped XHTML) of that compilation

fetch(out_dir, limit=None)
  limit=N    -> metadata for N newest-starting in-force versions and their EPUBs
  limit=None -> all in-force metadata to versions.jsonl and every EPUB into epub/<titleId>.epub (resumable: existing files skipped;
                titles whose EPUB returns 404 are listed in epub_missing.txt)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://api.prod.legislation.gov.au/v1"
SELECT = "titleId,start,retrospectiveStart,name,status,registerId,compilationNumber"
FILTER = "isCurrent eq true and status eq 'InForce'"  # a start-date bound is added at run time (future-dated versions have no document yet)


def _doc_url(v, rect=0, utn=0, vol=0):
    return (
        "%s/documents(titleId='%s',start=%s,retrospectiveStart=%s,rectificationVersionNumber=%d,type='Primary',"
        "uniqueTypeNumber=%d,volumeNumber=%d,format='Epub')" % (API, v["titleId"], v["start"], v["retrospectiveStart"], rect, utn, vol)
    )


def _alt_doc_urls(v):
    """Rectified titles have no rectificationVersionNumber=0 EPUB: list the real Primary EPUB documents."""
    flt = "titleId eq '%s' and start eq %s and retrospectiveStart eq %s and type eq 'Primary' and format eq 'Epub'" % (
        v["titleId"],
        v["start"],
        v["retrospectiveStart"],
    )
    rows = http.get_json(API + "/documents", params={"$filter": flt}).get("value") or []
    rows.sort(key=lambda r: (-r.get("rectificationVersionNumber", 0), r.get("volumeNumber", 0), r.get("uniqueTypeNumber", 0)))
    return [_doc_url(v, r.get("rectificationVersionNumber", 0), r.get("uniqueTypeNumber", 0), r.get("volumeNumber", 0)) for r in rows]


def _versions(limit):
    skip, n = 0, 0
    while True:
        top = 500 if limit is None else min(500, limit - n)
        if top <= 0:
            return
        flt = FILTER + " and start lt " + dt.datetime.utcnow().strftime("%Y-%m-%dT00:00:00")
        page = http.get_json(
            API + "/versions", params={"$filter": flt, "$select": SELECT, "$orderby": "start desc,titleId", "$top": top, "$skip": skip}
        )
        rows = page.get("value") or []
        for r in rows:
            yield r
        n += len(rows)
        skip += len(rows)
        if len(rows) < top:
            return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "epub").mkdir(parents=True, exist_ok=True)
    index = out_dir / "versions.jsonl"
    missing = out_dir / "epub_missing.txt"
    files, n, got = [str(index)], 0, 0
    with open(index, "w", encoding="utf-8") as fh, open(missing, "a" if limit is None else "w") as miss:
        for v in _versions(limit):
            fh.write(json.dumps(v, ensure_ascii=False) + "\n")
            n += 1
            dest = out_dir / "epub" / (v["titleId"] + ".epub")
            if dest.exists():
                continue
            ok = False
            try:
                http.download(_doc_url(v), str(dest), max_bytes=60_000_000)
                ok = True
            except http.FetchError as e:
                if e.status not in (404, 400):
                    raise
                for alt in _alt_doc_urls(v):
                    try:
                        http.download(alt, str(dest), max_bytes=60_000_000)
                        ok = True
                        break
                    except http.FetchError as e2:
                        if e2.status not in (404, 400):
                            raise
            if ok:
                got += 1
                files.append(str(dest))
            else:
                miss.write(v["titleId"] + "\n")
    return {"files": files, "records": n, "notes": "%d version rows, %d EPUBs downloaded" % (n, got)}

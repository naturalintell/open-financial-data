"""Fetch uspto-patent-litigation-docket: USPTO Open Data Portal bulk product PTLITIG (district court patent litigation docket reports 1963-2016).

ODP bulk-data API (same as the patentsview source; verified without a key only to the extent that api.uspto.gov answers 401):
  GET https://api.uspto.gov/api/v1/datasets/products/PTLITIG?includeFiles=true&offset=&limit=   header X-API-KEY
  -> bulkDataProductBag[0].productFileBag.fileDataBag[] with fileName, fileSize, fileDownloadURI
Research dataset of patent cases filed in US district courts (parties, court, dates, patents asserted).
Needs USPTO_API_KEY in .env (ID.me verified USPTO.gov account).

fetch(out_dir, limit=None)
  limit=N    -> sample: newest file of the product; roughly the first N records read from the head of the stream
  limit=None -> every file of the product (cumulative files: the newest is enough; set NEWEST_ONLY=False for all), resumable
"""

import struct
import zlib
from pathlib import Path

from ofd import config, http

API = "https://api.uspto.gov/api/v1/datasets/products/"
PRODUCT = "PTLITIG"
NEWEST_ONLY = False
BYTES_PER_RECORD = 400
KEY_HELP = (
    "Free key: sign in at https://data.uspto.gov with a USPTO.gov account, verify it with ID.me, "
    "then open Manage API Key (https://data.uspto.gov/apikey). Add USPTO_API_KEY=... to .env."
)


def _files(key, latest=False, page=100):
    offset = 0
    while True:
        params = {"includeFiles": "true", "offset": offset, "limit": page}
        if latest:
            params["latest"] = "true"
        data = http.get_json(API + PRODUCT, params=params, headers={"X-API-KEY": key, "Accept": "application/json"})
        bag = (data.get("bulkDataProductBag") or [{}])[0]
        batch = (bag.get("productFileBag") or {}).get("fileDataBag") or []
        for f in batch:
            yield f
        if latest or len(batch) < page:
            return
        offset += page


def _uri(f):
    return f.get("fileDownloadURI") or (API + "files/%s/%s" % (PRODUCT, f["fileName"]))


def _inflate_head(blob):
    if blob[:4] != b"PK\x03\x04":
        return None, blob
    (method,) = struct.unpack("<H", blob[8:10])
    fnlen, exlen = struct.unpack("<HH", blob[26:30])
    name = blob[30 : 30 + fnlen].decode("utf-8", "replace")
    data = blob[30 + fnlen + exlen :]
    raw = zlib.decompressobj(-15).decompress(data) if method == 8 else data
    return name, raw


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    key = config.require("USPTO_API_KEY", KEY_HELP)
    if limit is not None:
        f = next(iter(_files(key, latest=True)))
        r = http.get(_uri(f), headers={"X-API-KEY": key}, max_bytes=max(400000, limit * BYTES_PER_RECORD))
        name, raw = _inflate_head(r.content)
        cut = raw.rfind(b"\n")
        raw = raw[:cut] if cut > 0 else raw
        dest = out_dir / ("%s_head%s" % (PRODUCT, Path(name or f["fileName"]).suffix or ".txt"))
        dest.write_bytes(raw)
        return {"files": [str(dest)], "records": raw.count(b"\n"), "notes": "head of %s" % f["fileName"]}
    files = []
    listing = list(_files(key, latest=NEWEST_ONLY))
    for f in listing:
        if ".dta." in f["fileName"] or f["fileName"].endswith("dta.zip"):
            continue  # Stata duplicates of the CSV tables
        dest = out_dir / Path(f["fileName"]).name
        if not dest.exists():
            http.download(_uri(f), dest, headers={"X-API-KEY": key}, timeout=600)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d files saved" % len(files)}

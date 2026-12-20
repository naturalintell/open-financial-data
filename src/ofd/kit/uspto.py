"""USPTO Open Data Portal (ODP) Bulk Data API: product file listings, sample heads and full downloads.

    from ofd.kit import uspto

    uspto.fetch(out_dir, limit, products, sample_product, key_help, record_mark=None, bytes_per_record=6000)

The API (``api.uspto.gov``) needs ``USPTO_API_KEY`` in ``.env``; without it ``config.NeedsSetup`` is raised with
``key_help``. Request shape follows https://data.uspto.gov/apis/bulk-data/product:

  GET /api/v1/datasets/products/{productIdentifier}?includeFiles=true&offset=&limit=   (header X-API-KEY)
        -> bulkDataProductBag[0].productFileBag.fileDataBag[] with fileName, fileSize, fileDownloadURI

Full mode downloads every file of every product into ``<product>/``. Sample mode reads the head of the newest file
of ``sample_product`` through a byte-limited request and inflates the first zip member as far as the bytes reach.
``file_records``, ``download_uri`` and ``inflate_head`` are pure.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from .. import config, http

API = "https://api.uspto.gov/api/v1/datasets/products/"


def api_key(key_help: str) -> str:
    """``USPTO_API_KEY`` from ``.env``, or ``NeedsSetup`` carrying ``key_help``."""
    return config.require("USPTO_API_KEY", key_help)


def file_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The file records of one product listing response (empty when the bag is missing)."""
    bag = (data.get("bulkDataProductBag") or [{}])[0]
    return (bag.get("productFileBag") or {}).get("fileDataBag") or []


def download_uri(product: str, f: Dict[str, Any]) -> str:
    """Download URL of a file record: its ``fileDownloadURI``, else the documented files path."""
    return f.get("fileDownloadURI") or (API + "files/%s/%s" % (product, f["fileName"]))


def inflate_head(blob: bytes) -> Tuple[Optional[str], bytes]:
    """Inflate as much of the first member of a truncated zip stream as ``blob`` allows. Returns (member name, bytes)."""
    if blob[:4] != b"PK\x03\x04":
        return None, blob
    (method,) = struct.unpack("<H", blob[8:10])
    fnlen, exlen = struct.unpack("<HH", blob[26:30])
    name = blob[30 : 30 + fnlen].decode("utf-8", "replace")
    data = blob[30 + fnlen + exlen :]
    raw = zlib.decompressobj(-15).decompress(data) if method == 8 else data
    return name, raw


def list_files(product: str, key: str, latest: bool = False, page: int = 100) -> Iterator[Dict[str, Any]]:
    """Yield file records of a product, paging with offset/limit (or only the newest file)."""
    offset = 0
    while True:
        params: Dict[str, Any] = {"includeFiles": "true", "offset": offset, "limit": page}
        if latest:
            params["latest"] = "true"
        data = http.get_json(API + product, params=params, headers={"X-API-KEY": key, "Accept": "application/json"})
        batch = file_records(data)
        yield from batch
        if latest or len(batch) < page:
            return
        offset += page


def cut_sample(raw: bytes, record_mark: Optional[bytes]) -> Tuple[bytes, int]:
    """Cut ``raw`` at the last complete record and count the records. Records start with ``record_mark`` or, when
    that is None, are lines."""
    cut = raw.rfind(record_mark) if record_mark else raw.rfind(b"\n")
    raw = raw[:cut] if cut > 0 else raw
    return raw, (raw.count(record_mark) if record_mark else raw.count(b"\n"))


def sample(
    out_dir: Path, key: str, limit: int, sample_product: str, record_mark: Optional[bytes], bytes_per_record: int
) -> Tuple[Path, int, str]:
    """Save the head of the newest file of ``sample_product``. Returns (path, records, source file name)."""
    files = list(list_files(sample_product, key, latest=True))
    if not files:
        raise http.FetchError("no files listed for product %s" % sample_product)
    f = files[0]
    r = http.get(download_uri(sample_product, f), headers={"X-API-KEY": key}, max_bytes=max(400_000, limit * bytes_per_record))
    name, raw = inflate_head(r.content)
    ext = Path(name or f["fileName"]).suffix or ".txt"
    raw, n = cut_sample(raw, record_mark)
    dest = out_dir / ("%s_head%s" % (sample_product, ext))
    dest.write_bytes(raw)
    return dest, n, f["fileName"]


def fetch(
    out_dir: Any,
    limit: Optional[int],
    products: List[str],
    sample_product: str,
    key_help: str,
    record_mark: Optional[bytes] = None,
    bytes_per_record: int = 6000,
) -> Dict[str, Any]:
    """The fetch contract for a set of ODP bulk-data products."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    key = api_key(key_help)
    if limit is not None:
        dest, n, fname = sample(out_dir, key, limit, sample_product, record_mark, bytes_per_record)
        return {"files": [str(dest)], "records": n, "notes": "head of %s (%s)" % (fname, sample_product)}
    files: List[str] = []
    for product in products:
        for f in list_files(product, key):
            dest = out_dir / product / Path(f["fileName"]).name
            if not dest.exists():
                http.download(download_uri(product, f), dest, headers={"X-API-KEY": key}, timeout=300)
            files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d files saved" % len(files)}

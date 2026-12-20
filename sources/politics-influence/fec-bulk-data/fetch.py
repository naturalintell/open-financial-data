"""Fetch fec-bulk-data: FEC campaign-finance bulk files, one zip per two-year cycle and file family.

Families (https://www.fec.gov/data/browse-data/?tab=bulk-data):
  cn candidate master | cm committee master | ccl candidate-committee linkages
  indiv itemized individual contributions (Schedule A, the huge one) | pas2 committee-to-candidate
  oth committee-to-committee transfers | oppexp operating expenditures
  weball / webl / webk summary files for candidates, house-senate campaigns, PACs
plus the official column-header CSVs (the data files themselves have no header row).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest cycle with data; for every family the first N data rows of the
                zip member, read through HTTP Range requests (zips are not downloaded)
  limit=None -> every cycle 1980..current, every family, zips saved as-is (resumable)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://www.fec.gov/files/bulk-downloads/"
FAMILIES = ["cn", "cm", "ccl", "indiv", "pas2", "oth", "oppexp", "weball", "webl", "webk"]
HEADERS = {
    "cn": "cn_header_file.csv",
    "cm": "cm_header_file.csv",
    "ccl": "ccl_header_file.csv",
    "indiv": "indiv_header_file.csv",
    "pas2": "pas2_header_file.csv",
    "oth": "oth_header_file.csv",
    "oppexp": "oppexp_header_file.csv",
}
FIRST_CYCLE = 1980


def _cycles_newest_first():
    y = dt.date.today().year + (dt.date.today().year % 2)
    while y >= FIRST_CYCLE:
        yield y
        y -= 2


def _zip_head_lines(url, limit, prefix=1_500_000):
    """First `limit` lines of the first member of a zip, from only the first bytes of the file.

    FEC's S3 origin answers 416 to Range requests that start after the first MiB, so the
    central directory at the end of the zip cannot be read remotely. Instead take a prefix,
    parse the first local file header and inflate the stream as far as it goes.
    """
    import struct
    import zlib

    raw = http.get(url, max_bytes=prefix).content
    if raw[:4] != b"PK\x03\x04":
        raise http.FetchError("not a zip: %s" % url, None, url)
    nlen, elen = struct.unpack("<HH", raw[26:30])
    method = struct.unpack("<H", raw[8:10])[0]
    body = raw[30 + nlen + elen :]
    if method == 8:
        body = zlib.decompressobj(-zlib.MAX_WBITS).decompress(body)
    lines = body.decode("latin-1").split("\n")[:-1]  # last line is cut mid-row
    return lines[:limit]


def _url(cycle, fam):
    return "%s%d/%s%02d.zip" % (BASE, cycle, fam, cycle % 100)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for fam, name in HEADERS.items():  # tiny, always fetched
        dest = out_dir / "headers" / name
        if not dest.exists():
            http.download(BASE + "data_dictionaries/" + name, dest)
        files.append(str(dest))
    for cycle in _cycles_newest_first():
        got = 0
        have_indiv = False
        for fam in FAMILIES:
            url = _url(cycle, fam)
            try:
                if limit is None:
                    dest = out_dir / str(cycle) / Path(url).name
                    if not dest.exists():
                        http.download(url, dest)
                    files.append(str(dest))
                    got += 1
                    continue
                head = _zip_head_lines(url, limit)
            except http.FetchError as e:
                if e.status in (403, 404, 416):  # 416 = empty placeholder zip for a cycle not started
                    continue
                raise
            dest = out_dir / str(cycle) / (fam + ".txt")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("\n".join(head) + "\n", encoding="utf-8")
            rows += len(head)
            files.append(str(dest))
            got += 1
            have_indiv = have_indiv or fam == "indiv"
        if limit is not None and have_indiv:
            break  # sample mode: one cycle is enough
    return {"files": files[:20], "records": rows, "notes": "limit = rows per family file, one cycle in sample mode"}

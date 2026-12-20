"""Fetch hathitrust-hathifiles-econ-law: HathiTrust Hathifiles, the metadata and rights inventory of every digitised volume.

Source: https://www.hathitrust.org/files/hathifiles/ (listing in hathi_file_list.json): a monthly full file
hathi_full_YYYYMMDD.txt.gz (~1.2 GB gzip, one tab-separated row per volume: htid, rights code, title, author, imprint, lccn,
oclc, isbn, language, rights_date_used, ...) and daily update files. The full file is the inventory from which
public-domain volumes (rights pd / pdus) are chosen for the separate full-text request route.
  hathi_full_<date>.txt.gz   the full file (full run)
  head.tsv                   decompressed first rows (sample)
fetch(out_dir, limit=None)
  limit=N    -> sample: first 8 MB of the latest full file via HTTP Range, decompressed, first N rows kept
  limit=None -> the whole latest full file (resumable download)
Hathifiles carry no subject or call number column: selecting economics, finance and law needs a join to the catalogue
record (https://catalog.hathitrust.org/api/volumes/brief/htid/<htid>.json or the MARC dump); see source.json.
"""

import zlib
from pathlib import Path

from ofd import http

LISTING = "https://www.hathitrust.org/files/hathifiles/hathi_file_list.json"
FIELDS = "https://www.hathitrust.org/files/hathifiles/hathi_field_list.txt"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    listing = http.get_json(LISTING)
    full = sorted((x for x in listing if x.get("full")), key=lambda x: x["filename"])[-1]
    fields = out_dir / "hathi_field_list.txt"
    fields.write_text(http.get_text(FIELDS), encoding="utf-8")
    if limit is None:
        dest = out_dir / full["filename"]
        http.download(full["url"], str(dest))
        return {
            "files": [str(fields), str(dest)],
            "records": None,
            "notes": "full file %s, %d bytes gzip" % (full["filename"], full["size"]),
        }
    raw = http.get(full["url"], max_bytes=8_000_000).content
    d = zlib.decompressobj(31)
    text = d.decompress(raw).decode("utf-8", errors="replace")
    lines = text.split("\n")[:limit]
    head = out_dir / "head.tsv"
    head.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "files": [str(fields), str(head)],
        "records": len(lines),
        "notes": "sample from %s (%d bytes gzip in total)" % (full["filename"], full["size"]),
    }

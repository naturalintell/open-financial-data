"""Fetch ror-research-organization-registry: the ROR (Research Organization Registry) data dump.

Zenodo concept record 6347574 always resolves to the newest dump:
  https://zenodo.org/api/records/6347574/versions/latest  -> files[] (v2.x-YYYY-MM-DD-ror-data.zip, about 41 MB)
The zip holds <version>-ror-data.json (about 340 MB, ROR v2 schema: id, names, types, locations, links,
relationships, external_ids incl. GRID, ISNI, Wikidata and Fundref) and a flattened .csv (about 60 MB).

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N*2 KB of the JSON member, read from the remote zip by HTTP Range
  limit=None -> download the whole zip (resumable) and keep it as is
"""

from pathlib import Path

from ofd import http

LATEST = "https://zenodo.org/api/records/6347574/versions/latest"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rec = http.get_json(LATEST)
    f = next(x for x in rec["files"] if x["key"].endswith("ror-data.zip"))
    url = f["links"]["self"]
    if limit is not None:
        z = http.open_remote_zip(url)
        member = next(n for n in z.namelist() if n.endswith(".json"))
        dest = out_dir / "ror-data-head.json"
        with z.open(member) as src:
            blob = src.read(limit * 2048)
        dest.write_bytes(blob)
        return {
            "files": [str(dest)],
            "records": blob.count(b'"ror_display"'),
            "notes": "head of %s (dump %s)" % (member, rec["metadata"]["title"]),
        }
    dest = out_dir / f["key"]
    if not dest.exists():
        http.download(url, dest, timeout=300)
    return {"files": [str(dest)], "records": 0, "notes": "full dump %s" % f["key"]}

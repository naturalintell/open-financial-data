"""Fetch zenodo-bitcointalk-bounties-altcoins: Bitcointalk Bounties(Altcoins) subforum comments (Zenodo 7813450, CC-BY 4.0).

limit=N    -> first N MB of labeled/comments_author.tsv and labeled/comments_other.tsv, read from the
              7.4 GB zip through HTTP Range requests (no full download)
limit=None -> the same two members in full (about 2.5 GB uncompressed), streamed out of the 7.4 GB zip through
              Range requests; a member that already exists on disk is skipped (the other 13 members are
              spreadsheets, templated participation rows and raw HTML repeats, not needed)
"""

from pathlib import Path

from ofd import http

URL = "https://zenodo.org/api/records/7813450/files/Bitcointalk%20Bounties(Altcoins)%20Dataset.zip/content"
MEMBERS = ["Bounties(Altcoins)/labeled/comments_author.tsv", "Bounties(Altcoins)/labeled/comments_other.tsv"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    z = http.open_remote_zip(URL)
    files, rows = [], 0
    for name in MEMBERS:
        p = out_dir / Path(name).name
        if limit is None:
            if p.exists():
                files.append(str(p))
                continue
            tmp = p.with_suffix(".part")
            with z.open(name) as f, open(tmp, "wb") as o:
                while True:
                    chunk = f.read(1 << 22)
                    if not chunk:
                        break
                    o.write(chunk)
                    rows += chunk.count(b'\t"<div class=""post""')
            tmp.rename(p)
            files.append(str(p))
            continue
        with z.open(name) as f:
            data = f.read(limit * 1_000_000)
        data = data[: data.rfind(b"\n") + 1]
        p.write_bytes(data)
        files.append(str(p))
        rows += data.count(b'\t"<div class=""post""')
    return {"files": files, "records": rows, "notes": "head of each TSV (oldest threads first)"}

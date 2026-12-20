"""Fetch opencitations-index: OpenCitations Index, the open citation graph (every DOI-to-DOI citation, CC0).

Bulk dump: Figshare article 24356626 ("OpenCitations Index CSV dataset of all the citation data"), listed through the
Figshare API as about 94 zip files (38 GB, 2.4 billion citations). Each zip holds CSV files with columns
oci, citing, cited, creation, timespan, journal_sc, author_sc (identifiers are OMID, DOI, PMID, OpenAlex ids).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N CSV rows of the first zip, read by HTTP Range requests (the zip is not
                downloaded)
  limit=None -> every zip of the newest version, resumable (existing files are skipped)
"""

from pathlib import Path

from ofd import http

ARTICLE = "https://api.figshare.com/v2/articles/24356626"


def files():
    meta = http.get_json(ARTICLE)
    return meta, sorted(meta.get("files", []), key=lambda f: f["name"])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta, flist = files()
    if limit is not None:
        first = flist[0]
        z = http.open_remote_zip(first["download_url"])
        name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        dest = out_dir / "sample_citations.csv"
        rows = 0
        with z.open(name) as src, open(dest, "wb") as out:
            for line in src:
                out.write(line)
                rows += 1
                if rows > limit:  # header plus limit rows
                    break
        return {
            "files": [str(dest)],
            "records": rows - 1,
            "notes": "first %d rows of %s inside %s (version %s, %d zips, %.1f GB in all)"
            % (rows - 1, name, first["name"], meta.get("version"), len(flist), sum(f["size"] for f in flist) / 1e9),
        }
    got, total = [], 0
    for f in flist:
        dest = out_dir / f["name"]
        if not dest.exists():
            http.download(f["download_url"], dest)
        got.append(str(dest))
        total += dest.stat().st_size
    return {"files": got[:60], "records": len(got), "notes": "%d zips, %.1f GB" % (len(got), total / 1e9)}

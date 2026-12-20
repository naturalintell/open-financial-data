"""Fetch zenodo-bitcointalk-board1-scrape: Bitcointalk 'Bitcoin Discussion' board topics (Zenodo 7924639, CC-BY 4.0).

limit=N    -> read N topic CSVs out of output.zip through HTTP Range requests (no full download)
limit=None -> download the whole 330 MB output.zip (resumable) and keep it raw
"""

from pathlib import Path

from ofd import http

ZIP_URL = "https://zenodo.org/api/records/7924639/files/output.zip/content"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "output.zip"
        http.download(ZIP_URL, dest)
        return {"files": [str(dest)], "records": 0, "notes": "full zip of ~58,645 topic CSVs; unzip and parse later"}
    z = http.open_remote_zip(ZIP_URL)
    names = [i for i in z.infolist() if i.filename.endswith(".csv")]
    step = max(1, len(names) // limit)  # spread over the archive, not the first N
    files, posts = [], 0
    for info in names[::step][:limit]:
        data = z.read(info)
        p = out_dir / Path(info.filename).name
        p.write_bytes(data)
        files.append(str(p))
        posts += data.count(b"\nhttps://bitcointalk.org/index.php?topic=")
    return {"files": files, "records": posts, "notes": f"{len(files)} topic CSVs sampled from {len(names)}"}

"""Fetch realtor-com-research-data: Realtor.com Economic Research housing data (inventory, hotness, listing metrics).

realtor.com/research/data lists CSVs on the public bucket econdata.s3-us-west-2.amazonaws.com (Reports/Core inventory metrics by
country/state/metro/county/ZIP, current and monthly history; Reports/Hotness; weekly aggregates). The page is scraped for links so new files
are picked up automatically.
  limit=N    -> sample mode: first N files (smallest geographies first), each capped at 1 MB
  limit=None -> every listed CSV (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.realtor.com/research/data/"
ORDER = ["Country", "State", "Metro", "County", "Zip"]


def links():
    html = http.get_text(PAGE)
    found = sorted(set(re.findall(r'https://econdata\.s3[^"\s<>]+\.csv', html)))

    def rank(u):
        name = u.rsplit("/", 1)[1]
        return (next((i for i, g in enumerate(ORDER) if g in name), 9), "History" in name, name)

    return sorted(found, key=rank)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = links()
    if limit is not None:
        urls = urls[:limit]
    files, nbytes = [], 0
    for u in urls:
        dest = out_dir / u.split("/Reports/", 1)[1].replace("/", "__")
        if not dest.exists():
            http.download(u, dest, max_bytes=1_000_000 if limit is not None else None)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %d bytes" % (len(files), nbytes)}

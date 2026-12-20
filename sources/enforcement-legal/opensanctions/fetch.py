"""Fetch opensanctions.

OpenSanctions bulk exports (data.opensanctions.org): the default collection (sanctions, PEPs, crime, debarment,
~4M entities) as FollowTheMoney JSON lines, plus the flat CSV and dataset catalogue.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files of FILES, each cut at SAMPLE_BYTES (HTTP Range)
  limit=None -> every file in full (resumable via .part files; existing files are skipped)
"""

from pathlib import Path

from ofd import http

SAMPLE_BYTES = 3_000_000
FILES = {
    "index.json": "https://data.opensanctions.org/datasets/latest/default/index.json",
    "entities.ftm.json": "https://data.opensanctions.org/datasets/latest/default/entities.ftm.json",
    "targets.simple.csv": "https://data.opensanctions.org/datasets/latest/default/targets.simple.csv",
    "catalogue.json": "https://data.opensanctions.org/datasets/latest/index.json",
}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = list(FILES.items())
    if limit is not None:
        items = items[:limit]
    files, total = [], 0
    for name, url in items:
        dest = out_dir / name
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        r = http.download(url, dest, max_bytes=SAMPLE_BYTES if limit is not None else None, timeout=300, resume=limit is None)
        files.append(str(dest))
        total += r["bytes"]
    return {
        "files": files,
        "records": len(files),
        "notes": "%d files, %.1f MB written%s"
        % (len(files), total / 1e6, " (sample cut at %d MB each)" % (SAMPLE_BYTES // 10**6) if limit is not None else ""),
    }

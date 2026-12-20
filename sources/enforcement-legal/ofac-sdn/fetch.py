"""Fetch ofac-sdn.

OFAC Specially Designated Nationals (SDN) and consolidated non-SDN lists from the Sanctions List Service
(sanctionslistservice.ofac.treas.gov), in XML, CSV and the Advanced (full-attribute) XML.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files of FILES, each cut at SAMPLE_BYTES (HTTP Range)
  limit=None -> every file in full (resumable via .part files; existing files are skipped)
"""

from pathlib import Path

from ofd import http

SAMPLE_BYTES = 3_000_000
FILES = {
    "sdn.xml": "https://sanctionslistservice.ofac.treas.gov/api/publicationpreview/exports/sdn.xml",
    "sdn_advanced.xml": "https://sanctionslistservice.ofac.treas.gov/api/publicationpreview/exports/sdn_advanced.xml",
    "consolidated.xml": "https://sanctionslistservice.ofac.treas.gov/api/publicationpreview/exports/consolidated.xml",
    "cons_advanced.xml": "https://sanctionslistservice.ofac.treas.gov/api/publicationpreview/exports/cons_advanced.xml",
    "sdn.csv": "https://sanctionslistservice.ofac.treas.gov/api/publicationpreview/exports/sdn.csv",
    "add.csv": "https://sanctionslistservice.ofac.treas.gov/api/publicationpreview/exports/add.csv",
    "alt.csv": "https://sanctionslistservice.ofac.treas.gov/api/publicationpreview/exports/alt.csv",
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

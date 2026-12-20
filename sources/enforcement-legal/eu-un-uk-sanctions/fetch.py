"""Fetch eu-un-uk-sanctions.

Consolidated sanctions lists of the UN Security Council, the UK (FCDO/OFSI UK Sanctions List) and the EU
(Financial Sanctions Files, anonymous public token published by the European Commission).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files of FILES, each cut at SAMPLE_BYTES (HTTP Range)
  limit=None -> every file in full (resumable via .part files; existing files are skipped)
"""

from pathlib import Path

from ofd import http

SAMPLE_BYTES = 3_000_000
FILES = {
    "un_consolidated.xml": "https://scsanctions.un.org/resources/xml/en/consolidated.xml",
    "uk_sanctions_list.xml": "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml",
    "eu_fsf_full.xml": "https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw",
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

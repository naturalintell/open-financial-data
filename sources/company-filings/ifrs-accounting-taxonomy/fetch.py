"""Fetch ifrs-accounting-taxonomy: IFRS Accounting Taxonomy (full IFRS), annual releases 2014-2025.

The taxonomy files are served openly from https://xbrl.ifrs.org/taxonomy/<release>/ because filers' software resolves
them there. For each release the concept schema plus the English label and documentation linkbases are saved under
out_dir/<release>/:
  full_ifrs/full_ifrs-cor_<release>.xsd             concept definitions
  full_ifrs/labels/lab_full_ifrs-en_<release>.xml   labels
  full_ifrs/labels/doc_full_ifrs-en_<release>.xml   definitions and IFRS paragraph wording

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N files of the newest release, each cut at 2 MB
  limit=None -> every known release (resumable: existing files are skipped; unknown dates answer 404 and are skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://xbrl.ifrs.org/taxonomy/"
RELEASES = [
    "2026-03-26",
    "2025-03-27",
    "2024-03-27",
    "2023-03-23",
    "2022-03-24",
    "2021-03-24",
    "2020-03-16",
    "2019-03-27",
    "2018-03-16",
    "2017-03-09",
    "2016-03-31",
    "2015-03-11",
    "2014-03-05",
]
PATTERNS = ["full_ifrs/labels/lab_full_ifrs-en_%s.xml", "full_ifrs/labels/doc_full_ifrs-en_%s.xml", "full_ifrs/full_ifrs-cor_%s.xsd"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, nbytes = [], 0, 0
    cap = 2 * 1024 * 1024 if limit else None
    for rel in RELEASES:
        for pat in PATTERNS:
            if limit is not None and n >= limit:
                break
            path = pat % rel
            dest = out_dir / rel / path
            if not dest.exists():
                try:
                    r = http.download(BASE + rel + "/" + path, dest, max_bytes=cap, retries=1)
                except http.FetchError as e:
                    if e.status == 404:
                        break  # release does not exist
                    raise
                nbytes += r["bytes"]
            n += 1
            files.append(str(dest))
        if limit is not None and n >= limit:
            break
    return {"files": files[:20], "records": n, "notes": "%d files, %d bytes downloaded this run" % (n, nbytes)}

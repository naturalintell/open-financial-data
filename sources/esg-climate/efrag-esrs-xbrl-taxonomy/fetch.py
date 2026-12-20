"""Fetch efrag-esrs-xbrl-taxonomy: EFRAG ESRS Set 1 XBRL Taxonomy (CSRD sustainability reporting).

Served openly from https://xbrl.efrag.org/taxonomy/esrs/<release>/. The entry-point schema esrs_all.xsd points to
the concept schema (common/esrs_cor.xsd) and ~250 linkbases (labels, definitions, presentation, formula). The
fetcher walks every relative reference breadth-first and saves the files under out_dir/<release>/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files reached from the entry point
  limit=None -> every referenced file of every known release (resumable)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://xbrl.efrag.org/taxonomy/esrs/"
RELEASES = ["2023-12-22"]
REF = re.compile(r'(?:xlink:href|schemaLocation)="([^"#]+)')


def _norm(base, href):
    parts = (base.rsplit("/", 1)[0] + "/" + href).split("/") if "/" in base else [href]
    out = []
    for p in parts:
        if p == "..":
            if out:
                out.pop()
        elif p != ".":
            out.append(p)
    return "/".join(out)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n, nbytes = [], 0, 0
    for rel in RELEASES:
        todo, seen = ["esrs_all.xsd"], set()
        while todo and (limit is None or n < limit):
            path = todo.pop(0)
            if path in seen:
                continue
            seen.add(path)
            dest = out_dir / rel / path
            try:
                if not dest.exists():
                    nbytes += http.download(BASE + rel + "/" + path, dest, retries=1)["bytes"]
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            n += 1
            files.append(str(dest))
            if path.endswith((".xsd", ".xml")):
                for href in REF.findall(dest.read_text(encoding="utf-8", errors="replace")):
                    if not href.startswith("http") and href.endswith((".xsd", ".xml")):
                        todo.append(_norm(path, href))
    return {"files": files[:20], "records": n, "notes": "%d files, %d bytes downloaded this run" % (n, nbytes)}

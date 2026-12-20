"""Fetch theses-fr-soutenues-bulk: theses.fr national bulk file of French doctoral theses since 1985 (metadata plus French and English abstracts).

Source: data.gouv.fr dataset "theses-soutenues-en-france-depuis-1985" (Licence Ouverte 2.0). Resources: theses-soutenues.jsonl (1.97 GB),
.jsonl.gz (634 MB), .csv, .json. One JSON line per thesis: title (titres), abstracts in one or two languages (resumes), discipline,
subject headings (sujets, sujets_rameau), author, supervisors, institution, defence date, NNT identifier, accessibility (accessible oui/non).

fetch(out_dir, limit=None)
  limit=N    -> sample: resolve the current .jsonl.gz resource through the data.gouv.fr API and read the first ~6 MB of it with a
                Range request (a truncated gzip stream decodes up to the cut), keep the first N complete lines.
  limit=None -> download the whole .jsonl.gz (634 MB), resumable.
"""

import json
import zlib
from pathlib import Path

from ofd import http

DATASET = "https://www.data.gouv.fr/api/1/datasets/theses-soutenues-en-france-depuis-1985/"


def resource_url(title="theses-soutenues.jsonl.gz"):
    for r in http.get_json(DATASET)["resources"]:
        if r["title"] == title:
            return r["url"], r.get("filesize")
    raise http.FetchError("resource %s not found in dataset" % title)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    url, size = resource_url()
    if limit is not None:
        raw = http.get(url, max_bytes=6_000_000, accept_gzip=False).content
        text = zlib.decompressobj(31).decompress(raw).decode("utf-8", errors="replace")
        good = []
        for ln in text.split("\n")[:-1]:
            try:
                json.loads(ln)
            except ValueError:
                break
            good.append(ln)
            if len(good) >= limit:
                break
        dest = out_dir / "sample.jsonl"
        dest.write_text("\n".join(good) + "\n", encoding="utf-8")
        return {
            "files": [str(dest)],
            "records": len(good),
            "notes": "first %d lines of %s (%s bytes total)" % (len(good), url.rsplit("/", 1)[-1], size),
        }
    dest = out_dir / "theses-soutenues.jsonl.gz"
    http.download(url, dest, timeout=900)
    return {"files": [str(dest)], "records": None, "notes": "full gzip downloaded"}

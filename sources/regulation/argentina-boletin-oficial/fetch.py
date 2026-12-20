"""Fetch argentina-boletin-oficial: Boletin Oficial de la Republica Argentina, national normativa (Primera Seccion) from a keyless mirror.

Route used: Hugging Face dataset marianbasti/boletin-oficial-argentina, one JSON-lines file (boletin-oficial-argentina.jsonl, about 2.07 GB,
about 411,000 rows, laws from 1893 to today, refreshed daily from argentina.gob.ar/normativa). Fields: title, name, entity, summary, full_text,
url_in_articles, date, url. This is the Primera Seccion only (laws, decrees, resolutions, BCRA, CNV, tax, IGJ rules). It does NOT hold the Segunda
(company notices) or Tercera (procurement) sections.

The official site (https://www.boletinoficial.gob.ar) covers all three sections but is not read by this fetcher; it only downloads the mirror file.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: a window of N megabytes taken 85% of the way into the file (recent years), cut to whole JSON lines
  limit=None -> the whole JSONL file (resumable: the download helper resumes a partial file)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://huggingface.co/datasets/marianbasti/boletin-oficial-argentina/resolve/main/boletin-oficial-argentina.jsonl"
NAME = "boletin-oficial-argentina.jsonl"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / NAME
    if limit is None:
        http.download(URL, dest)
        n = sum(1 for _ in dest.open("rb"))
        return {"files": [str(dest)], "records": n, "notes": "full file, %d rows, %d bytes" % (n, dest.stat().st_size)}
    total = http.content_length(URL) or 2_000_000_000
    start = int(total * 0.85)
    want = max(1, limit) * 1_000_000
    raw = http.get(URL, max_bytes=want, headers={"Range": "bytes=%d-%d" % (start, start + want - 1)}).content
    good = []
    for l in raw.split(b"\n")[1:-1]:  # drop the cut first and last lines
        try:
            json.loads(l)
            good.append(l)
        except ValueError:
            continue
    dest.write_bytes(b"\n".join(good) + b"\n")
    return {
        "files": [str(dest)],
        "records": len(good),
        "notes": "sample window of %d rows at offset %d of %d bytes" % (len(good), start, total),
    }

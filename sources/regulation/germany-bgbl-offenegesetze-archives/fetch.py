"""Fetch germany-bgbl-offenegesetze-archives: the German Federal Law Gazette (Bundesgesetzblatt) Part I and Part II, 1949-2021,
as yearly tar.bz2 archives of text-layer PDFs from OffeneGesetze.de (Open Knowledge Foundation Germany / Bundestag repositories).

The archive page https://offenegesetze.de/daten lists https://media.offenegesetze.de/bgbl1/<year>.tar.bz2 (Part I: statutes,
ordinances) and .../bgbl2/<year>.tar.bz2 (Part II: treaties, tax conventions, customs tariff, international agreements). Each
holds one PDF per gazette issue (cleaned, OCR text layer for the pre-1998 scans). The archives for 2022 and later answer 404
(the Bundesgesetzblatt moved to the official platform recht.bund.de in 2023: https://www.recht.bund.de/eli/bund/BGBl-1/<year>/<nr>/
regelungstext.pdf?__blob=publicationFile, a lead, not fetched here).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: stream the head of the Part I 1990 archive through a Range request, bz2-decompress incrementally and
                save the first N complete PDFs (default sample 4, about 6 MB downloaded)
  limit=None -> download every yearly archive found on the page that exists (resumable via .part files; about 10.7 GB),
                extraction and pdftotext left to the parse stage
"""

import bz2
import io
import re
import tarfile
from pathlib import Path

from ofd import http

PAGE = "https://offenegesetze.de/daten"
SAMPLE = "https://media.offenegesetze.de/bgbl1/1990.tar.bz2"


def _archives():
    html = http.get_text(PAGE)
    return sorted(set(re.findall(r"https://media\.offenegesetze\.de/bgbl[12]/[0-9]{4}\.tar\.bz2", html)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit:
        raw = http.get(SAMPLE, max_bytes=max(4_000_000, limit * 3_000_000)).content
        data = bz2.BZ2Decompressor().decompress(raw)
        tf = tarfile.open(fileobj=io.BytesIO(data), mode="r|")
        files, n = [], 0
        try:
            for m in tf:
                if not m.isfile() or not m.name.endswith(".pdf"):
                    continue
                b = tf.extractfile(m).read()
                if len(b) != m.size:
                    break  # the range cut this member
                dest = out_dir / "bgbl1_1990" / Path(m.name).name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b)
                files.append(str(dest))
                n += 1
                if n >= limit:
                    break
        except (tarfile.ReadError, EOFError, OSError):
            pass
        return {"files": files, "records": n, "notes": "sample: %d complete PDFs from the head of %s" % (n, SAMPLE)}
    files = []
    for url in _archives():
        dest = out_dir / url.split("media.offenegesetze.de/")[1].replace("/", "_")
        if dest.exists():
            files.append(str(dest))
            continue
        try:
            http.download(url, dest, timeout=600)
            files.append(str(dest))
        except http.FetchError as e:
            if e.status not in (403, 404):
                raise
    return {"files": files[:20], "records": len(files), "notes": "%d yearly archives downloaded (not extracted)" % len(files)}

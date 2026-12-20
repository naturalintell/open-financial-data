"""Fetch france-dila-caselaw: French court decisions and regulator decisions, DILA open data (Legifrance dumps).

echanges.dila.gouv.fr/OPENDATA/{JADE,CAPP,INCA,CASS,CONSTIT,CNIL}/ each hold one "Freemium_<x>_global_<date>.tar.gz"
full dump (XML, one file per decision) plus daily incrementals <X>_<timestamp>.tar.gz.
  JADE   administrative courts + Conseil d'Etat + tax/finance appeals (1.2 GB)
  CASS   Cour de cassation published decisions (commercial, banking, insolvency chambers) (251 MB)
  INCA   Cour de cassation unpublished decisions (664 MB)
  CAPP   Courts of appeal (279 MB)
  CONSTIT Conseil constitutionnel (13 MB)
  CNIL   data-protection regulator decisions (19 MB)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N XML decisions streamed out of the first ~12 MB of the CASS global dump
                (HTTP Range + incremental gzip + tar stream; no full download)
  limit=None -> download the newest Freemium global dump of every dataset (resumable) plus all incrementals
                dated after it
"""

import io
import re
import tarfile
import zlib
from pathlib import Path

from ofd import http

BASE = "https://echanges.dila.gouv.fr/OPENDATA/"
DATASETS = ["CASS", "JADE", "INCA", "CAPP", "CONSTIT", "CNIL"]


def listing(ds):
    """[(name, size_text)] of tar.gz files in a dataset directory (Apache index page)."""
    html = http.get_text(BASE + ds + "/")
    return re.findall(r'href="([^"?/][^"]*\.tar\.gz)"', html)


def _newest_global(ds):
    names = [n for n in listing(ds) if n.startswith("Freemium_")]
    return sorted(names)[-1] if names else None


def _sample(out_dir, limit):
    name = _newest_global("CASS")
    url = BASE + "CASS/" + name
    raw = http.get(url, max_bytes=12_000_000).content
    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
    data = dec.decompress(raw)
    tf = tarfile.open(fileobj=io.BytesIO(data), mode="r|")
    n = 0
    files = []
    try:
        for m in tf:
            if not m.isfile() or not m.name.endswith(".xml"):
                continue
            body = tf.extractfile(m).read()
            dest = out_dir / "CASS" / Path(m.name).name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
            files.append(str(dest))
            n += 1
            if n >= limit:
                break
    except (tarfile.ReadError, EOFError):
        pass  # truncated tail of the range
    return files, n, name


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        files, n, name = _sample(out_dir, limit)
        return {"files": files[:20], "records": n, "notes": "decisions streamed from the first 12 MB of %s" % name}
    files = []
    for ds in DATASETS:
        g = _newest_global(ds)
        if not g:
            continue
        stamp = re.search(r"(\d{8}-\d{6})", g).group(1)
        todo = [g] + [n for n in listing(ds) if not n.startswith("Freemium_") and re.search(r"(\d{8}-\d{6})", n).group(1) > stamp]
        for n in todo:
            dest = out_dir / ds / n
            if not dest.exists():
                http.download(BASE + ds + "/" + n, dest, timeout=600)
            files.append(str(dest))
    return {"files": files[:50], "records": len(files), "notes": "%d archives" % len(files)}

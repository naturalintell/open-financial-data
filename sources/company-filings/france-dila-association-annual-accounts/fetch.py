"""Fetch france-dila-association-annual-accounts: DILA open data "Comptes des associations" (JOAFE).

The Direction de l'information legale et administrative publishes every annual-accounts filing of French associations
and foundations that must publish accounts in the Journal officiel des associations (JOAFE): the PDF of the filed
accounts (bilan, compte de resultat, annexe, often the auditor's report) plus a structured XML. Files are static tarballs at
https://echanges.dila.gouv.fr/OPENDATA/COMPTES_DES_ASSOCIATIONS/FLUX_HISTORIQUE/ (one per year, 25-46 GB each, containing
nested cptassoc_*.tar.gz, each holding pdf/<year>/<mmdd>/<SIREN>_<date>.pdf and the matching xml/...), plus daily deltas
in /FLUX/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: Range-read the first ~60 MB of the 2023 yearly tarball and unpack about the first N PDFs (+ XML)
  limit=None -> every yearly tarball in FLUX_HISTORIQUE (about 485 GB), downloaded resumably into tarballs/ and unpacked
                into pdf/ and xml/ (existing files skipped); then the FLUX deltas newer than the last yearly file
"""

import io
import re
import tarfile
from pathlib import Path

from ofd import http

BASE = "https://echanges.dila.gouv.fr/OPENDATA/COMPTES_DES_ASSOCIATIONS/"
SAMPLE_TAR = "FLUX_HISTORIQUE/assoccpt.2023.tar.gz"


def _unpack_stream(fileobj, out_dir, limit):
    """Stream-read an outer tar.gz whose members are nested cptassoc_*.tar.gz (possibly truncated); write pdf/xml members."""
    n, files = 0, []
    outer = tarfile.open(fileobj=fileobj, mode="r|gz")
    try:
        for m in outer:
            if not m.isfile():
                continue
            if m.name.endswith((".pdf", ".xml")):
                # pre-2015 sets (assoccpt_pdf_YYYY, assoccpt_xml_YYYY) hold the files directly, not nested tarballs
                rel = re.sub(r"[^A-Za-z0-9_./-]", "_", m.name)
                dest = out_dir / ("pdf" if rel.endswith(".pdf") else "xml") / rel
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(outer.extractfile(m).read())
                if rel.endswith(".pdf"):
                    n += 1
                    files.append(str(dest))
                if limit is not None and n >= limit:
                    break
                continue
            blob = outer.extractfile(m).read()
            if not m.name.endswith(".tar.gz"):
                continue
            try:
                inner = tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz")
                members = [im for im in inner if im.isfile()]
            except (tarfile.TarError, EOFError, OSError):
                continue
            for im in members:
                rel = re.sub(r"[^A-Za-z0-9_./-]", "_", im.name)
                dest = out_dir / rel
                if dest.exists():
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(inner.extractfile(im).read())
                if rel.endswith(".pdf"):
                    n += 1
                    files.append(str(dest))
            if limit is not None and n >= limit:
                break
    except (tarfile.TarError, EOFError, OSError):
        pass  # truncated sample download ends mid-member
    return n, files


def _list(path):
    html = http.get_text(BASE + path)
    return [h for h in re.findall(r'href="([^"?/][^"]*\.tar\.gz)"', html)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tar_dir = out_dir / "tarballs"
    tar_dir.mkdir(exist_ok=True)
    if limit is not None:
        dest = tar_dir / "sample_head.tar.gz"
        http.download(BASE + SAMPLE_TAR, dest, max_bytes=60_000_000, resume=False)
        with open(dest, "rb") as fh:
            n, files = _unpack_stream(fh, out_dir, limit)
        dest.unlink()
        return {"files": files[:19], "records": n, "notes": "first %d PDFs of the 2023 tarball head (60 MB range)" % n}
    n, files = 0, []
    names = ["FLUX_HISTORIQUE/" + h for h in _list("FLUX_HISTORIQUE/")]
    names += ["FLUX/" + h for h in _list("FLUX/")]
    for rel in names:
        dest = tar_dir / rel.replace("/", "_")
        marker = dest.with_name(dest.name + ".done")
        if marker.exists():
            continue
        http.download(BASE + rel, dest, timeout=600, retries=6)
        with open(dest, "rb") as fh:
            k, f = _unpack_stream(fh, out_dir, None)
        n += k
        files += f[:3]
        marker.write_text("ok")
        dest.unlink()  # keep disk use bounded: tarballs are 25-46 GB each
    return {"files": files[:19], "records": n, "notes": "%d PDFs unpacked from %d tarballs" % (n, len(names))}

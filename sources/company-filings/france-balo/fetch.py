"""Fetch france-balo: BALO (Bulletin des annonces legales obligatoires), DILA open data.

The BALO carries the legally mandatory notices of French listed companies and issuers:
annual and quarterly accounts, notices of general meetings, capital operations, prospectus
notices, mergers. DILA publishes one archive per issue (balo_YYYYMMDDnnn.taz = gzip tar with
a balo_*.xml index of notices and the notice PDFs), plus historic archives.

  root dir            current-year daily .taz files
  FluxHistorique/Y/   2017-2021 daily .taz; 2022-2025 one Y.tar.gz per year (about 1.7 GB each)
  FluxHistorique/2005-2016  html.zip, pdf.zip (2.9 GB), "xml complet.zip" (index of every notice)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent daily .taz archives (each unpacked to the XML index)
  limit=None -> every archive listed above, resumable (existing files skipped)
"""

import re
import tarfile
from pathlib import Path
from urllib.parse import quote, unquote

from ofd import http

BASE = "https://echanges.dila.gouv.fr/OPENDATA/BALO/"
LINK = re.compile(r'href="([^"?/][^"]*?\.(?:taz|tar\.gz|zip))"', re.I)


def _list(url):
    html = http.get_text(url)
    return [unquote(h) for h in LINK.findall(html)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "issues").mkdir(parents=True, exist_ok=True)
    files, notices, n = [], 0, 0

    daily = sorted(_list(BASE), reverse=True)
    if limit is not None:
        daily = daily[:limit]
    for name in daily:
        dest = out_dir / "issues" / name
        if not dest.exists():
            http.download(BASE + quote(name), dest)
        n += 1
        files.append(str(dest))
        # keep a readable copy of the XML index next to the archive
        xml_dest = out_dir / "issues" / (name.rsplit(".", 1)[0] + ".xml")
        if not xml_dest.exists():
            with tarfile.open(dest, "r:gz") as tf:
                for m in tf.getmembers():
                    if re.match(r"\./?balo_\d+\.xml$", m.name) or re.match(r"balo_\d+\.xml$", m.name):
                        xml_dest.write_bytes(tf.extractfile(m).read())
                        break
        if xml_dest.exists():
            notices += len(re.findall(r"<ANNONCE_REF>", xml_dest.read_text(encoding="utf-8", errors="replace")))
    if limit is None:
        # historic years
        years = [y.strip("/") for y in re.findall(r'href="(20\d\d/)"', http.get_text(BASE + "FluxHistorique/"))]
        for y in sorted(years, reverse=True):
            for name in _list(BASE + "FluxHistorique/%s/" % y):
                dest = out_dir / "history" / y / name
                if not dest.exists():
                    http.download(BASE + "FluxHistorique/%s/%s" % (y, quote(name)), dest)
                files.append(str(dest))
        for name in _list(BASE + "FluxHistorique/2005/"):
            dest = out_dir / "history" / "2005-2016" / name
            if not dest.exists():
                http.download(BASE + "FluxHistorique/2005/" + quote(name), dest)
            files.append(str(dest))
    return {"files": files[:20], "records": notices, "notes": "%d daily issues, %d notices indexed" % (n, notices)}

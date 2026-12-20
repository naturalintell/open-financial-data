"""Fetch de-bundestag-open-data-plenary-drucksachen: German Bundestag open data (plenary protocols, printed papers, member master data).

Bundestag open data page https://www.bundestag.de/services/opendata lists files through ajax filterlists (no key):
  /ajax/filterlist/de/services/opendata/488214-488214   Plenarprotokolle per Wahlperiode (WP 1-19) as zips of XML, 30-60 MB each
  /ajax/filterlist/de/services/opendata/488006-488006   Drucksachen per WP (WP 1-19) as zips of XML (full text of bills, motions, reports), 67-318 MB
  /ajax/filterlist/de/services/opendata/866354-866354   WP 20 plenary protocols, one XML per sitting
  /ajax/filterlist/de/services/opendata/1058442-1058442 WP 21 plenary protocols, one XML per sitting (current term)
  /resource/blob/472878/MdB-Stammdaten.zip              master data of all members since 1949
A listing page returns 10 items per call (?offset=N pages through them).

Output: files/<name> as downloaded (zip or xml)
fetch(out_dir, limit=None)
  limit=N    -> N members read from pp19.zip, N from drs19.zip (remote zip, HTTP Range), plus the newest WP21 sitting xml
  limit=None -> every zip and sitting xml listed (about 1.9 GB), resumable
"""

import re
from pathlib import Path

from ofd import http

LIST = "https://www.bundestag.de/ajax/filterlist/de/services/opendata/%s-%s"
STAMM = "https://www.bundestag.de/resource/blob/472878/MdB-Stammdaten.zip"
LISTS = {"zips_plenary": "488214", "zips_drucksachen": "488006", "wp20": "866354", "wp21": "1058442"}


def _links(list_id, pages=None):
    """Distinct xml/zip links of one filterlist, paged by offset until no new link appears."""
    seen, offset = [], 0
    while pages is None or offset // 10 < pages:
        html = http.get_text(LIST % (list_id, list_id), params={"offset": offset})
        found = re.findall(r'href="(https://www\.bundestag\.de/resource/blob/[^"]+\.(?:xml|zip))"', html)
        new = [u for u in dict.fromkeys(found) if u not in seen]
        if not new:
            break
        seen += new
        offset += 10
    return seen


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    d = out_dir / "files"
    d.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        for u in _links("488214")[:1] + _links("488006")[:1]:
            z = http.open_remote_zip(u)
            names = [m for m in z.namelist() if m.endswith(".xml")][:limit]
            for m in names:
                dest = d / (Path(u).stem + "_" + m)
                dest.write_bytes(z.read(m))
                files.append(str(dest))
                n += 1
        u = _links("1058442", pages=1)[0]
        dest = d / ("wp21_" + Path(u).name)
        http.download(u, dest)
        files.append(str(dest))
        return {"files": files, "records": n + 1, "notes": "%d xml documents" % (n + 1)}
    urls = [STAMM]
    for lid in LISTS.values():
        urls += _links(lid)
    for u in urls:
        dest = d / (Path(u).parent.name + "_" + Path(u).name)  # blob id keeps WP files with the same name apart
        if not dest.exists():
            http.download(u, dest)
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d files" % n}

"""Fetch austria-ris-bgbl-lgbl-gazettes: Austrian authentic federal and provincial law gazettes from the RIS open data API.

RIS (Rechtsinformationssystem des Bundes) OGD API v2.6, keyless:
  https://data.bka.gv.at/ris/api/v2.6/Bundesrecht?Applikation=BgblAuth   BGBl I/II/III authentic, since 2004 (about 19,100 items)
  https://data.bka.gv.at/ris/api/v2.6/Landesrecht?Applikation=LgblAuth   nine provincial law gazettes, authentic (about 12,200 items)
Each hit lists its document files (Xml, Html, Rtf, authentic Pdf) under Dokumentliste/ContentReference/Urls/ContentUrl; the
Xml file is saved. Paging: Seitennummer + DokumenteProSeite (Ten, Twenty, Fifty, OneHundred).

Output: ris/<app>/<id>.xml and ris/<app>/<id>.meta.json (the API hit with ELI, title, type, date).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest items of each application
  limit=None -> every page of both applications (resumable: existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://data.bka.gv.at/ris/api/v2.6/%s"
APPS = [("Bundesrecht", "BgblAuth"), ("Landesrecht", "LgblAuth")]


def _as_list(x):
    return x if isinstance(x, list) else ([x] if x else [])


def _xml_url(hit):
    dl = hit.get("Data", {}).get("Dokumentliste") or {}
    for ref in _as_list(dl.get("ContentReference") if isinstance(dl, dict) else None):
        for c in _as_list((ref.get("Urls") or {}).get("ContentUrl")):
            if c.get("DataType") == "Xml":
                return c["Url"]
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n, nbytes = [], 0, 0
    for area, app in APPS:
        page, got = 1, 0
        while True:
            d = http.get_json(
                API % area,
                params={"Applikation": app, "DokumenteProSeite": "OneHundred", "Seitennummer": page},
                headers={"Accept": "application/json"},
            )
            res = d["OgdSearchResult"]["OgdDocumentResults"]
            hits = _as_list(res.get("OgdDocumentReference"))
            if not hits:
                break
            for h in hits:
                if limit is not None and got >= limit:
                    break
                url, ident = _xml_url(h), h["Data"]["Metadaten"]["Technisch"]["ID"]
                if not url:
                    continue
                dest = out_dir / "ris" / app / (ident + ".xml")
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    http.download(url, dest)
                    dest.with_suffix(".meta.json").write_text(json.dumps(h["Data"]["Metadaten"], ensure_ascii=False), encoding="utf-8")
                got += 1
                n += 1
                nbytes += dest.stat().st_size
                if len(files) < 20:
                    files.append(str(dest))
            if limit is not None and got >= limit:
                break
            if page * 100 >= int(res["Hits"]["#text"]):
                break
            page += 1
    return {"files": files, "records": n, "notes": "%d XML documents, %.2f MB" % (n, nbytes / 1e6)}

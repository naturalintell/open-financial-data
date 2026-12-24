"""Fetch france-assemblee-nationale-open-data: French National Assembly open data (votes, bills, amendments, debates, deputies).

Official static repository https://data.assemblee-nationale.fr/static/openData/repository/<legislature>/...
(Licence Ouverte / Open Licence). Per legislature (XV 2017-22, XVI 2022-24, XVII 2024-) the zips are:
  loi/scrutins/Scrutins.json.zip                      one JSON per public vote (scrutin) with each deputy's position
  loi/dossiers_legislatifs/Dossiers_Legislatifs.json.zip   bill files: stages, texts, rapporteurs
  loi/amendements_div_legis/Amendements.json.zip      every amendment with its full text and sponsor (about 400 MB zip)
  vp/syceronbrut/syseron.xml.zip                      compte rendu integral of plenary sittings (full verbatim)
  amo/acteurs_mandats_organes_divises/AMO50_...json.zip    deputies, mandates, bodies (legislature 17)
XV uses the file names Scrutins_XV.json.zip and Dossiers_Legislatifs_XV.json.zip and has no amendment file at this path.

Output: <legislature>/<name>.zip (full run)  or  sample/<legislature>/<dataset>/<member> (a few members per dataset)
fetch(out_dir, limit=None)
  limit=N    -> N members from each dataset of legislature 17 (zips read remotely by HTTP Range; the amendment zip,
                which cannot be listed remotely, is read through its first local entries)
  limit=None -> download every zip listed above (resumable), about 1.3 GB
"""

import zlib
from pathlib import Path

from ofd import http

BASE = "https://data.assemblee-nationale.fr/static/openData/repository/"
FILES = [
    ("17", "loi/scrutins/Scrutins.json.zip"),
    ("16", "loi/scrutins/Scrutins.json.zip"),
    ("15", "loi/scrutins/Scrutins_XV.json.zip"),
    ("17", "loi/dossiers_legislatifs/Dossiers_Legislatifs.json.zip"),
    ("16", "loi/dossiers_legislatifs/Dossiers_Legislatifs.json.zip"),
    ("15", "loi/dossiers_legislatifs/Dossiers_Legislatifs_XV.json.zip"),
    ("17", "loi/amendements_div_legis/Amendements.json.zip"),
    ("16", "loi/amendements_div_legis/Amendements.json.zip"),
    ("17", "vp/syceronbrut/syseron.xml.zip"),
    ("16", "vp/syceronbrut/syseron.xml.zip"),
    ("15", "vp/syceronbrut/syseron.xml.zip"),
    ("17", "amo/acteurs_mandats_organes_divises/AMO50_acteurs_mandats_organes_divises.json.zip"),
]


def _local_entries(url, n, head_bytes=3_000_000):
    """Yield up to n (name, bytes) from the start of a zip without its central directory."""
    buf = http.get(url, max_bytes=head_bytes).content
    pos, got = 0, 0
    while got < n and buf[pos : pos + 4] == b"PK\x03\x04":
        nlen = int.from_bytes(buf[pos + 26 : pos + 28], "little")
        xlen = int.from_bytes(buf[pos + 28 : pos + 30], "little")
        name = buf[pos + 30 : pos + 30 + nlen].decode("utf-8", "replace")
        start = pos + 30 + nlen + xlen
        d = zlib.decompressobj(-15)
        try:
            data = d.decompress(buf[start:])
        except zlib.error:
            break
        if not d.eof:
            break
        end = len(buf) - len(d.unused_data)
        if buf[end : end + 4] == b"PK\x07\x08":
            end += 16
        pos = end
        got += 1
        yield name, data


def _open_zip(url, local):
    """Remote-Range zip open; some of these files intermittently fail (the server republishes them), so retry,
    then fall back to downloading the whole zip (the zips used here are under 50 MB)."""
    import zipfile

    for _ in range(3):
        try:
            return http.open_remote_zip(url)
        except (zipfile.BadZipFile, http.FetchError):
            continue
    local.parent.mkdir(parents=True, exist_ok=True)
    http.download(url, local)
    return zipfile.ZipFile(local)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n = [], 0
    if limit is not None:
        for leg, rel in [f for f in FILES if f[0] == "17"]:
            url = BASE + leg + "/" + rel
            tag = rel.split("/")[1]
            dest = out_dir / "sample" / leg / tag
            dest.mkdir(parents=True, exist_ok=True)
            if "amendements" in rel:
                items = _local_entries(url, limit)
            else:
                z = _open_zip(url, out_dir / "sample" / leg / (tag + ".zip"))
                names = [m for m in z.namelist() if not m.endswith("/")][:limit]
                items = ((m, z.read(m)) for m in names)
            for name, data in items:
                p = dest / Path(name).name
                p.write_bytes(data)
                files.append(str(p))
                n += 1
        return {"files": files, "records": n, "notes": "%d members across the legislature-17 datasets" % n}
    failed = []
    for leg, rel in FILES:
        dest = out_dir / leg / Path(rel).name
        if dest.exists():
            files.append(str(dest))
            continue
        try:
            r = http.download(BASE + leg + "/" + rel, dest)
        except http.FetchError as e:
            if e.status == 404:
                continue
            if e.status is not None:
                raise
            failed.append(leg + "/" + rel)  # the server drops some large downloads; the rest are still worth having
            continue
        files.append(r["path"])
        n += 1
    if failed and not files:
        raise http.FetchError("every download failed: " + ", ".join(failed))
    notes = "%d zips" % n + ("; failed after retries (rerun to resume): " + ", ".join(failed) if failed else "")
    return {"files": files, "records": n, "notes": notes}

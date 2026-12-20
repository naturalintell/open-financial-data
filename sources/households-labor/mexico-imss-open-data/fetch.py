"""Fetch mexico-imss-open-data: IMSS (Mexican Social Security Institute) insured-worker cross-tabs, monthly files 1997 to present (CKAN datasets asg-YYYY).

https://datos.imss.gob.mx/api/3/action/package_show?id=asg-{year} lists one csv per month (asg-YYYY-MM-DD.csv, 350-390 MB each in recent years): pipe-delimited cells of
delegation / subdelegation / state / municipality x economic sector x employer size x sex x age band x salary band with counts of insured workers, jobs, wage mass.
Also the data dictionary, glossary and methodology (datasets named diccionario-de-datos-..., glosario-..., metodologias-...).

fetch(out_dir, limit=None)
  limit=N    -> sample: first N lines of the newest monthly csv (Range read, nothing else downloaded)
  limit=None -> every monthly csv for 1997 onward plus the documentation resources, resumable (about 100 GB)
"""

import re
from pathlib import Path

from ofd import http

API = "https://datos.imss.gob.mx/api/3/action/"
DOC_DATASETS = [
    "diccionario-de-datos-puestos-de-trabajo-afiliados-y-asegurados-sin-un-empleo-asociado",
    "glosario-datos-abiertos-puestos-de-trabajo-afiliados-y-asegurados-sin-un-empleo-asociado",
    "metodologias-de-calculo-puestos-de-trabajo-afiliados-y-asegurados-sin-un-empleo-asociado",
    "guia-de-usuarios-puestos-de-trabajo-afiliados-y-asegurados-sin-un-empleo-asociado",
]


def _asg_names():
    names = http.get_json(API + "package_list")["result"]
    return sorted(n for n in names if re.fullmatch(r"asg-\d{4}", n))


def _resources(name):
    return [
        r
        for r in http.get_json(API + "package_show", params={"id": name})["result"]["resources"]
        if (r.get("format") or "").upper() == "CSV"
    ]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        res = _resources(_asg_names()[-1])
        res.sort(key=lambda r: r["name"])
        r = res[-1]
        raw = http.get(r["url"], max_bytes=max(4000, limit * 140)).content
        lines = raw.split(b"\n")[: limit + 1]  # raw bytes: the files are ISO-8859-1 (tama\xf1o_patron), do not re-encode
        dest = out_dir / (r["name"].rsplit(".", 1)[0] + "_head.csv")
        dest.write_bytes(b"\n".join(lines) + b"\n")
        return {"files": [str(dest)], "records": len(lines) - 1, "notes": "head of %s (%s bytes in full)" % (r["name"], r.get("size"))}
    for name in DOC_DATASETS:
        try:
            pkg = http.get_json(API + "package_show", params={"id": name})["result"]
        except http.FetchError:
            continue
        for r in pkg["resources"]:
            dest = out_dir / "docs" / re.sub(r"[^A-Za-z0-9._-]", "_", r.get("name") or r["url"].rsplit("/", 1)[1])
            if not dest.exists():
                http.download(r["url"], dest)
            files.append(str(dest))
    for name in _asg_names():
        for r in _resources(name):
            dest = out_dir / name / r["name"]
            if not dest.exists():
                http.download(r["url"], dest)
            files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d files; csv is pipe-delimited ISO-8859-1 (latin-1)" % len(files)}

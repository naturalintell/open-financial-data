"""Fetch france-amf-portfolio-management-companies: AMF list of authorised portfolio management companies (SGP).

data.gouv.fr dataset 651427eaf6eab90fa3db2da3 ("Liste des societes de gestion de portefeuille agreees par l'AMF"),
refreshed daily; the CSV sits on an AMF object store under a timestamped name, so the current URL is read from the
data.gouv.fr API each run. One row per (management company x authorised activity/sub-activity), with LEI and SIRET.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N lines of the CSV
  limit=None -> the whole CSV, saved under its publication date
"""

from pathlib import Path

from ofd import http

API = "https://www.data.gouv.fr/api/1/datasets/651427eaf6eab90fa3db2da3/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = http.get_json(API)
    res = [r for r in meta.get("resources", []) if (r.get("format") or "").lower() == "csv"]
    if not res:
        raise RuntimeError("no CSV resource in dataset")
    url = res[0]["url"]
    if limit is not None:
        text = http.get(url, max_bytes=max(20000, limit * 400)).content.decode("utf-8-sig", errors="replace")
        lines = text.splitlines(True)[: limit + 1]
        dest = out_dir / "liste_sgp_sample.csv"
        dest.write_text("".join(lines), encoding="utf-8")
        return {"files": [str(dest)], "records": len(lines) - 1, "notes": url}
    stamp = (meta.get("last_update") or "")[:10] or "latest"
    dest = out_dir / ("liste_sgp_%s.csv" % stamp)
    if not dest.exists():
        http.download(url, dest)
    return {"files": [str(dest)], "records": max(0, dest.read_bytes().count(b"\n") - 1), "notes": url}

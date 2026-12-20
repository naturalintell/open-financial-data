"""Fetch brazil-tesouro-transparente-public-debt: Brazilian federal and state public debt datasets from Tesouro Transparente (CKAN).

Portal API: https://www.tesourotransparente.gov.br/ckan/api/3/action/package_show?id=<package>
Packages (CSV and XLSX resources are saved; PDF explanatory notes are skipped):
  estoque-da-divida-publica-federal                  stock of the federal public debt (DPF) by instrument/holder, monthly
  emissoes-e-resgates-divida-publica-federal         issuance and redemptions of the DPF
  fatores-de-variacao-da-divida-publica-federal      drivers of change in the DPF stock
  estoque-da-divida-de-estados-e-do-distrito-federal state and DF debt stock
  servico-da-divida-de-estados-e-do-distrito-federal state and DF debt service
  divida-consolidada-estados                         consolidated state debt

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N packages, resources capped at about 1 MB each
  limit=None -> every resource of every package (about 15 MB), existing files skipped
"""

from pathlib import Path

from ofd import http

CKAN = "https://www.tesourotransparente.gov.br/ckan/api/3/action/package_show"
PACKAGES = [
    "estoque-da-divida-publica-federal",
    "emissoes-e-resgates-divida-publica-federal",
    "fatores-de-variacao-da-divida-publica-federal",
    "estoque-da-divida-de-estados-e-do-distrito-federal",
    "servico-da-divida-de-estados-e-do-distrito-federal",
    "divida-consolidada-estados",
]
WANT = {"CSV": ".csv", "XLSX": ".xlsx", "XLS": ".xls"}
SAMPLE_CAP = 1_000_000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pkgs = PACKAGES if limit is None else PACKAGES[:limit]
    files, notes = [], []
    for pk in pkgs:
        meta = http.get_json(CKAN, params={"id": pk})["result"]
        for i, res in enumerate(meta["resources"]):
            ext = WANT.get((res.get("format") or "").upper())
            if not ext or not res.get("url"):
                continue
            dest = out_dir / ("%s_%d%s" % (pk, i, ext))
            if not dest.exists():
                size = int(res.get("size") or 0)
                # this CKAN host answers a Range that runs past the end of a file with 416, so only cap big files
                cap = SAMPLE_CAP if (limit is not None and size > SAMPLE_CAP) else None
                http.download(res["url"], dest, max_bytes=cap)
            files.append(str(dest))
            notes.append("%s %s %d bytes" % (pk, ext, dest.stat().st_size))
    return {"files": files, "records": len(files), "notes": "; ".join(notes)}

"""Fetch eu-publications-office-finance-publications: English-language publications of the EU institutions and bodies
that deal with finance, the budget, tax, competition, trade and financial supervision, from the Publications Office
Cellar repository (studies, reports, European Court of Auditors special and annual reports, DG ECFIN economic papers,
EIB reports, DG TAXUD and DG COMP studies, ESMA/EIOPA/EBA/SRB reports, EP ECON briefings).

  SPARQL    https://publications.europa.eu/webapi/rdf/sparql   list works by author body and resource type (no key)
  Content   http://publications.europa.eu/resource/cellar/{uuid}   content negotiation: Accept: application/pdf,
            Accept-Language: eng; falls back to XHTML. A 300 answer lists manifestation items; the first one is used.

Authors where other catalogued nodes already hold the same text (ECB, ESRB: ecb-research-publications, esrb-publications-...)
are left out on purpose.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest works (round robin over nothing: plain newest-first across all authors)
  limit=None -> every work, author by author in pages of 1000; resumable (existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
CELLAR = "http://publications.europa.eu/resource/cellar/"
AUTH = "http://publications.europa.eu/resource/authority/corporate-body/"
RT = "http://publications.europa.eu/resource/authority/resource-type/"
AUTHORS = "ECA ECFIN EIB EIF FISMA TAXUD BUDG ESMA EBA EIOPA SRB EP_ECON COMP TRADE OLAF".split()
TYPES = "PUB_GEN STU REPORT REPORT_SPECIAL REPORT_ANNUAL".split()
PREFIX = "PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> "
PAGE = 1000


def _query(offset, rows):
    return PREFIX + (
        "SELECT DISTINCT ?w ?d ?a ?rt WHERE { VALUES ?a { %s } VALUES ?rt { %s } "
        "?w cdm:work_created_by_agent ?a . ?w cdm:work_has_resource-type ?rt . ?w cdm:work_date_document ?d . "
        "?e cdm:expression_belongs_to_work ?w . "
        "?e cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG> } "
        "ORDER BY DESC(?d) ?w OFFSET %d LIMIT %d"
        % (" ".join("<%s%s>" % (AUTH, a) for a in AUTHORS), " ".join("<%s%s>" % (RT, t) for t in TYPES), offset, rows)
    )


def _list(offset, rows):
    data = http.get_json(SPARQL, params={"query": _query(offset, rows)}, headers={"Accept": "application/sparql-results+json"}, timeout=180)
    return [{k: v["value"] for k, v in b.items()} for b in data["results"]["bindings"]]


def _save(uuid, year, author, out_dir):
    for accept, ext in (("application/pdf", "pdf"), ("application/xhtml+xml", "xhtml")):
        dest = out_dir / author / ("%s_%s.%s" % (year, uuid, ext))
        if dest.exists():
            return dest
        headers = {"Accept": accept, "Accept-Language": "eng"}
        try:
            http.download(CELLAR + uuid, dest, headers=headers, retries=2)
            return dest
        except http.FetchError as e:
            if e.status == 300:
                m = re.search(r"cellar:([0-9a-f-]+\.[0-9]{4}\.[0-9]{2})", str(e))
                if m:
                    try:
                        http.download(CELLAR + m.group(1) + "/DOC_1", dest, headers=headers, retries=2)
                        return dest
                    except http.FetchError as e2:
                        if e2.status not in (400, 404, 406):
                            raise
                continue
            if e.status in (400, 404, 406):
                continue
            raise
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, nbytes, missing, offset = [], 0, 0, 0, 0
    meta = open(out_dir / "works.jsonl", "a", encoding="utf-8")
    while True:
        rows = _list(offset, PAGE if limit is None else max(limit * 2, 10))
        if not rows:
            break
        for r in rows:
            if limit is not None and n >= limit:
                break
            uuid = r["w"].rsplit("/", 1)[1]
            author = r["a"].rsplit("/", 1)[1]
            dest = _save(uuid, r["d"][:4], author, out_dir)
            if dest is None:
                missing += 1
                continue
            n += 1
            nbytes += dest.stat().st_size
            meta.write(
                '{"uuid":"%s","date":"%s","author":"%s","type":"%s","file":"%s"}\n'
                % (uuid, r["d"], author, r["rt"].rsplit("/", 1)[1], dest.name)
            )
            if len(files) < 20:
                files.append(str(dest))
        offset += len(rows)
        if limit is not None and n >= limit:
            break
        if len(rows) < PAGE and limit is None:
            break
    meta.close()
    return {"files": files, "records": n, "notes": "%d documents, %.1f MB, %d without English PDF/XHTML" % (n, nbytes / 1e6, missing)}

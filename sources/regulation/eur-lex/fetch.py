"""Fetch eur-lex: EU legislation (regulations, directives, decisions) from the Publications Office Cellar repository.

Cellar is the official open repository behind EUR-Lex. eur-lex.europa.eu itself answers scripts with a 202 challenge page, so
the documented Cellar endpoints are used instead:

  SPARQL    https://publications.europa.eu/webapi/rdf/sparql      list CELEX numbers, document dates and types (no key)
  Content   http://publications.europa.eu/resource/celex/{CELEX}  content negotiation: Accept: application/zip;mtype=fmx4
            (Formex 4 XML in a zip), falling back to application/xhtml+xml, text/html and finally application/pdf (older acts
            often exist only as PDF), always with Accept-Language: eng

Documents are listed one month at a time (CELEX sector 3: REG, DIR, DEC, newest first) and saved as
out_dir/{year}/{CELEX}.fmx4.zip, .xhtml, .html or .pdf (whichever English format exists first).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest documents
  limit=None -> every month from the newest back to 1952 (resumable: existing files are skipped)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import http

SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
RES = "http://publications.europa.eu/resource/celex/"
TYPES = ["REG", "DIR", "DEC", "REG_IMPL", "REG_DEL", "DIR_IMPL", "DIR_DEL", "DEC_IMPL", "DEC_DEL", "REG_FINANC", "DEC_FRAMEWORK"]
START_YEAR = 1952
PREFIX = "PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "
TYPE_LIST = ",".join("<http://publications.europa.eu/resource/authority/resource-type/%s>" % t for t in TYPES)


def _query(first, last):
    return PREFIX + (
        "SELECT DISTINCT ?celex ?date WHERE { ?w cdm:resource_legal_id_celex ?celex . ?w cdm:work_has_resource-type ?type . "
        '?w cdm:work_date_document ?date . FILTER(?type IN (%s)) FILTER(STRSTARTS(STR(?celex), "3")) '
        'FILTER(?date >= "%s"^^xsd:date && ?date < "%s"^^xsd:date) } ORDER BY DESC(?date) ?celex' % (TYPE_LIST, first, last)
    )


def _months():
    today = dt.date.today()
    y, m = today.year, today.month
    while y >= START_YEAR:
        first = dt.date(y, m, 1)
        last = dt.date(y + (m == 12), (m % 12) + 1, 1)
        yield first, last
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)


def _listing(first, last):
    data = http.get_json(SPARQL, params={"query": _query(first, last)}, headers={"Accept": "application/sparql-results+json"}, timeout=180)
    return [(b["celex"]["value"], b["date"]["value"][:4]) for b in data["results"]["bindings"]]


def _save(celex, year, out_dir):
    safe = re.sub(r"[^0-9A-Za-z_()-]", "_", celex)
    for ext, accept in (
        ("fmx4.zip", "application/zip;mtype=fmx4"),
        ("xhtml", "application/xhtml+xml"),
        ("html", "text/html"),
        ("pdf", "application/pdf"),
    ):
        dest = out_dir / year / ("%s.%s" % (safe, ext))
        if dest.exists():
            return dest
        try:
            http.download(RES + celex, dest, headers={"Accept": accept, "Accept-Language": "eng"})
            return dest
        except http.FetchError as e:
            if e.status in (400, 404, 406):  # no such format or no English expression
                continue
            raise
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, nbytes = [], 0, 0
    for first, last in _months():
        for celex, year in _listing(first, last):
            if limit is not None and n >= limit:
                break
            dest = _save(celex, year, out_dir)
            if dest is None:
                continue
            n += 1
            nbytes += dest.stat().st_size
            if len(files) < 20:
                files.append(str(dest))
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "%d documents, %.1f MB" % (n, nbytes / 1e6)}

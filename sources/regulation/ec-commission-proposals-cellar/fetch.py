"""Fetch ec-commission-proposals-cellar: European Commission legislative proposals (COM) and staff working documents / impact assessments (SWD) from the Publications Office Cellar repository.

Cellar is the official open repository behind EUR-Lex (eur-lex.europa.eu itself answers scripts with a challenge page, so
only Cellar is used):

  SPARQL    https://publications.europa.eu/webapi/rdf/sparql      list CELEX numbers and dates (no key)
  Content   http://publications.europa.eu/resource/celex/{CELEX}  content negotiation, English: xhtml, html, then pdf.
            Documents made of several parts answer HTTP 300 with a list of manifestation items; the first item
            (DOC_1, the main text) is then fetched from /resource/cellar/{manifestation}/DOC_1.

CELEX sector 5: PC = proposal for a legal act (COM(YYYY) NNN final), SC = Commission staff working document
(SWD/SEC, which includes impact assessments, evaluations and Regulatory Scrutiny Board opinions).
Files are saved as out_dir/{year}/{CELEX}.{xhtml|html|pdf}, listed month by month, newest first.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest documents
  limit=None -> every month back to START_YEAR (resumable: existing files are skipped)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import http

SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
RES = "http://publications.europa.eu/resource/celex/"
START_YEAR = 1950
CELEX_RE = "^5[0-9]{4}(PC|SC)[0-9]{4}$"
PREFIX = "PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "


def _query(first, last):
    return PREFIX + (
        "SELECT DISTINCT ?celex ?date WHERE { ?w cdm:resource_legal_id_celex ?celex . ?w cdm:work_date_document ?date . "
        'FILTER(regex(STR(?celex), "%s")) FILTER(?date >= "%s"^^xsd:date && ?date < "%s"^^xsd:date) } '
        "ORDER BY DESC(?date) ?celex" % (CELEX_RE, first, last)
    )


def _months():
    today = dt.date.today()
    y, m = today.year, today.month
    while y >= START_YEAR:
        yield dt.date(y, m, 1), dt.date(y + (m == 12), (m % 12) + 1, 1)
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)


def _listing(first, last):
    data = http.get_json(SPARQL, params={"query": _query(first, last)}, headers={"Accept": "application/sparql-results+json"}, timeout=180)
    return [(b["celex"]["value"], b["date"]["value"]) for b in data["results"]["bindings"]]


CELLAR = "http://publications.europa.eu/resource/cellar/"
EXT = {"application/xhtml+xml": "xhtml", "text/html": "html", "application/pdf": "pdf"}


def _save(celex, date, out_dir):
    for accept in ("application/xhtml+xml", "text/html", "application/pdf"):
        ext = EXT[accept]
        dest = out_dir / date[:4] / ("%s.%s" % (celex, ext))
        if dest.exists():
            return dest
        headers = {"Accept": accept, "Accept-Language": "eng"}
        try:
            http.download(RES + celex, dest, headers=headers, retries=2)
            return dest
        except http.FetchError as e:
            if e.status == 300:  # several parts: take the main one (DOC_1) of the first manifestation
                m = re.search(r"cellar:([0-9a-f-]+\.[0-9]{4}\.[0-9]{2})", str(e))
                if not m:
                    continue
                try:
                    http.download(CELLAR + m.group(1) + "/DOC_1", dest, headers=headers, retries=2)
                    return dest
                except http.FetchError as e2:
                    if e2.status in (400, 404, 406):
                        continue
                    raise
            if e.status in (400, 404, 406):  # no such format or no English expression
                continue
            raise
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, nbytes, missing = [], 0, 0, 0
    for first, last in _months():
        for celex, date in _listing(first, last):
            if limit is not None and n >= limit:
                break
            dest = _save(celex, date, out_dir)
            if dest is None:
                missing += 1
                continue
            n += 1
            nbytes += dest.stat().st_size
            if len(files) < 20:
                files.append(str(dest))
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "%d documents, %.1f MB, %d without English text" % (n, nbytes / 1e6, missing)}

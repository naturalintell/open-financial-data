"""Fetch eurlex-consolidated-legislation-all-languages: consolidated versions of EU legislation (CELEX sector 0) in each EU language.

Consolidated texts are unofficial legal-in-force versions of a regulation, directive or decision with all amendments folded in,
one document per act and date of effect (CELEX 0YYYYTNNNN-YYYYMMDD, e.g. 02016R0679-20160504). From the Publications Office Cellar:

  SPARQL   https://publications.europa.eu/webapi/rdf/sparql                list CELEX numbers and dates (no key)
  Content  http://publications.europa.eu/resource/celex/{CELEX}            Accept: application/xhtml+xml, then text/html
                                                                            Accept-Language: eng | fra | deu ... (ISO 639-2)

Output: out_dir/{lang}/{year}/{CELEX}.{xhtml|html}. About 30% of versions have no HTML or XHTML manifestation and are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N consolidated versions of 2021, English
  limit=None -> every year 1952 to now, all 24 languages (resumable: existing files skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
RES = "http://publications.europa.eu/resource/celex/"
LANGS = "bul ces dan deu ell eng spa est fin fra gle hrv hun ita lit lav mlt nld pol por ron slk slv swe".split()
PREFIX = "PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "
CELEX_RE = "^0[0-9]{4}[RLD][0-9]{4}-[0-9]{8}$"


def _listing(year):
    q = PREFIX + (
        "SELECT DISTINCT ?c ?d WHERE { ?w cdm:resource_legal_id_celex ?c . ?w cdm:work_date_document ?d . "
        'FILTER(regex(STR(?c), "%s")) FILTER(?d >= "%d-01-01"^^xsd:date && ?d < "%d-01-01"^^xsd:date) } ORDER BY ?c'
        % (CELEX_RE, year, year + 1)
    )
    data = http.get_json(SPARQL, params={"query": q}, headers={"Accept": "application/sparql-results+json"}, timeout=240)
    return [b["c"]["value"] for b in data["results"]["bindings"]]


def _save(celex, lang, dest_dir):
    for ext, accept in (("xhtml", "application/xhtml+xml"), ("html", "text/html")):
        dest = dest_dir / ("%s.%s" % (celex, ext))
        if dest.exists():
            return dest
        try:
            http.download(RES + celex, dest, headers={"Accept": accept, "Accept-Language": lang}, retries=2)
            return dest
        except http.FetchError as e:
            if e.status in (400, 404, 406):
                continue
            raise
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, nbytes, missing = [], 0, 0, 0
    if limit is not None:
        years, langs = [2021], ["eng"]
    else:
        years, langs = range(dt.date.today().year, 1951, -1), LANGS
    for year in years:
        celexes = _listing(year)
        for lang in langs:
            for celex in celexes:
                if limit is not None and n >= limit + missing:
                    break
                dest = _save(celex, lang, out_dir / lang / str(year))
                if dest is None:
                    missing += 1
                    continue
                n += 1
                nbytes += dest.stat().st_size
                if len(files) < 20:
                    files.append(str(dest))
        if limit is not None:
            break
    return {"files": files, "records": n, "notes": "%d consolidated texts, %.1f MB, %d versions without HTML" % (n, nbytes / 1e6, missing)}

"""Fetch eu-official-journal-formex-all-languages: every issue of the Official Journal of the EU (L and C series) as Formex XML in each language.

Route documented by the Publications Office on data.europa.eu (datasets "Official Journals of the European Union <year>", CC-BY-4.0):
a SPARQL query on the Cellar endpoint lists, per year and language, each OJ issue with the URL of its Formex 4 zip.

  SPARQL    https://publications.europa.eu/webapi/rdf/sparql   (no key)
  Download  http://publications.europa.eu/resource/cellar/{id}.0006.02/zip   (one zip of Formex XML per OJ issue and language)

Each zip holds a table of contents (*.toc.xml) and one XML per act or notice (*.NNNNNNNN.xml, plus *.doc.xml wrappers).
Output: out_dir/{lang}/{year}/{OJ_issue_id}.zip, e.g. ENG/2023/JOL_2023_001_R.zip.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N issues of the newest full year (2023) in English
  limit=None -> every year 2004 to the current year for the 24 languages (about 20 000 zips per year; resumable, existing files skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
LANGS = "BUL CES DAN DEU ELL ENG SPA EST FIN FRA GLE HRV HUN ITA LIT LAV MLT NLD POL POR RON SLK SLV SWE".split()
START_YEAR = 2004


def _query(year, lang):
    return (
        "PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> "
        "SELECT DISTINCT ?OJ ?title ?date ?zip WHERE { ?work a cdm:official-journal . ?work cdm:work_date_document ?date . "
        "FILTER(substr(str(?date),1,4)='%s') ?work owl:sameAs ?OJ . FILTER(regex(str(?OJ),'/oj/')) "
        "?exp cdm:expression_title ?title . ?exp cdm:expression_uses_language ?lang . ?exp cdm:expression_belongs_to_work ?work . "
        "FILTER(?lang = <http://publications.europa.eu/resource/authority/language/%s>) "
        "?m cdm:manifestation_manifests_expression ?exp . ?m cdm:manifestation_type ?t . FILTER(str(?t)='fmx4') "
        "BIND(IRI(concat(?m,'/zip')) AS ?zip) } ORDER BY ?date ?OJ" % (year, lang)
    )


def _issues(year, lang):
    data = http.get_json(SPARQL, params={"query": _query(year, lang)}, headers={"Accept": "application/sparql-results+json"}, timeout=180)
    return [(b["OJ"]["value"].rsplit("/", 1)[-1], b["zip"]["value"]) for b in data["results"]["bindings"]]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, nbytes = [], 0, 0
    if limit is not None:
        jobs = [(2023, "ENG")]
    else:
        this = dt.date.today().year
        jobs = [(y, l) for y in range(this, START_YEAR - 1, -1) for l in LANGS]
    for year, lang in jobs:
        for oj, url in _issues(year, lang):
            if limit is not None and n >= limit:
                break
            dest = out_dir / lang / str(year) / (oj + ".zip")
            if not dest.exists():
                http.download(url, dest, timeout=180)
            n += 1
            nbytes += dest.stat().st_size
            if len(files) < 20:
                files.append(str(dest))
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "%d OJ issue zips, %.1f MB" % (n, nbytes / 1e6)}

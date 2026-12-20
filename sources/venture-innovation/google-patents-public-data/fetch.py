"""Fetch google-patents-public-data: Google Patents Public Data in BigQuery (patents-public-data.patents.publications).

Worldwide bibliographic data (~170M publications, 17 offices) with title, abstract, claims and description text for
US documents (other offices: abstract and claims where the office supplies them, plus machine translations of titles
and abstracts). Queried through the BigQuery REST API; BigQuery needs a Google Cloud project (the 1 TB/month free tier
covers sampling) and an OAuth access token. Nothing is created here: supply both through the environment.
  GCP_PROJECT       id of a Google Cloud project you own
  GCP_ACCESS_TOKEN  output of `gcloud auth print-access-token` (valid one hour)
fetch(out_dir, limit=None)
  limit=N    -> sample: N US grants from 2023 with title, abstract, first claims (jobs.query, maxResults N)
  limit=None -> year-by-year SELECTs (US grants with full text, then non-US title/abstract), every result page written to
                JSON, resumable per year (a .done marker). For the real bulk export prefer `bq extract` to a GCS bucket you own.
"""

import datetime
import json
import os
from pathlib import Path

from ofd import config, http

SQL_US = """SELECT publication_number, country_code, kind_code, application_number, family_id, publication_date, filing_date,
  (SELECT t.text FROM UNNEST(title_localized) t WHERE t.language='en' LIMIT 1) AS title,
  (SELECT a.text FROM UNNEST(abstract_localized) a WHERE a.language='en' LIMIT 1) AS abstract,
  (SELECT c.text FROM UNNEST(claims_localized) c WHERE c.language='en' LIMIT 1) AS claims,
  (SELECT d.text FROM UNNEST(description_localized) d WHERE d.language='en' LIMIT 1) AS description,
  ARRAY(SELECT cpc.code FROM UNNEST(cpc) cpc) AS cpc, ARRAY(SELECT a.name FROM UNNEST(assignee_harmonized) a) AS assignees
FROM `patents-public-data.patents.publications`
WHERE publication_date BETWEEN %d0101 AND %d1231 AND country_code='US' AND kind_code LIKE 'B%%'"""

# Non-US publications: bibliographic data plus English title and abstract only (their claims/descriptions are mostly
# not supplied in English), kept small enough to page through the REST API.
SQL_NON_US = """SELECT publication_number, country_code, kind_code, application_number, family_id, publication_date, filing_date,
  (SELECT t.text FROM UNNEST(title_localized) t WHERE t.language='en' LIMIT 1) AS title,
  (SELECT a.text FROM UNNEST(abstract_localized) a WHERE a.language='en' LIMIT 1) AS abstract,
  ARRAY(SELECT cpc.code FROM UNNEST(cpc) cpc) AS cpc, ARRAY(SELECT a.name FROM UNNEST(assignee_harmonized) a) AS assignees
FROM `patents-public-data.patents.publications`
WHERE publication_date BETWEEN %d0101 AND %d1231 AND country_code != 'US'"""


def _post(project, token, sql, max_results):
    url = "https://bigquery.googleapis.com/bigquery/v2/projects/%s/queries" % project
    body = {"query": sql, "useLegacySql": False, "maxResults": max_results, "timeoutMs": 60000}
    return http.request(url, method="POST", json_body=body, headers={"Authorization": "Bearer " + token}, timeout=120).json()


def _next(project, token, job, page_token, max_results):
    url = "https://bigquery.googleapis.com/bigquery/v2/projects/%s/queries/%s" % (project, job["jobId"])
    params = {"maxResults": max_results, "timeoutMs": 60000}
    if job.get("location"):
        params["location"] = job["location"]
    if page_token:
        params["pageToken"] = page_token
    return http.request(url, params=params, headers={"Authorization": "Bearer " + token}, timeout=120).json()


def _run(out_dir, tag, project, token, sql, limit):
    """Run one query and write every result page to <tag>-pNNNN.json (resumable: a .done marker skips finished queries).
    Rows keep BigQuery's REST shape ({f: [{v: ...}]}) with the schema in page 0."""
    done = out_dir / (tag + ".done")
    if done.exists() and limit is None:
        return sorted(out_dir.glob(tag + "-p*.json")), 0
    page = 0
    n = 0
    files = []
    res = _post(project, token, sql, limit or 10000)
    job = res.get("jobReference", {})
    while True:
        while not res.get("jobComplete", True):  # query still running: poll
            res = _next(project, token, job, None, limit or 10000)
        dest = out_dir / ("%s-p%04d.json" % (tag, page))
        dest.write_text(json.dumps(res), encoding="utf-8")
        files.append(dest)
        n += len(res.get("rows", []) or [])
        page += 1
        tok = res.get("pageToken")
        if not tok or (limit is not None and n >= limit):
            break
        res = _next(project, token, job, tok, 10000)
    if limit is None:
        done.write_text("ok")
    return files, n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    project = config.require("GCP_PROJECT", "A Google Cloud project id you own (BigQuery free tier is enough for samples).")
    token = config.require("GCP_ACCESS_TOKEN", "Run `gcloud auth print-access-token` and put the result in .env.")
    files, n = [], 0
    if limit is not None:
        # sample: same SELECT as the full US run, one year, capped rows (scans one year of one country: well inside 1 TB)
        got, k = _run(out_dir, "us-grants-2023", project, token, SQL_US % (2023, 2023) + " LIMIT %d" % limit, limit)
        return {"files": [str(f) for f in got], "records": k, "notes": "US grants 2023 sample"}
    # full run, per year: US grants with full text, then (OFD_GPAT_US_ONLY unset) non-US publications with title/abstract
    for y in range(1976, datetime.date.today().year + 1):
        got, k = _run(out_dir, "us-grants-%d" % y, project, token, SQL_US % (y, y), None)
        files += [str(f) for f in got]
        n += k
        if not os.environ.get("OFD_GPAT_US_ONLY"):
            got, k = _run(out_dir, "non-us-%d" % y, project, token, SQL_NON_US % (y, y), None)
            files += [str(f) for f in got]
            n += k
    return {
        "files": files,
        "records": n,
        "notes": "per-year query results paged with pageToken; a 1-hour token may expire "
        "mid-run (HTTP 401): refresh GCP_ACCESS_TOKEN and rerun, finished years are skipped. For the full export prefer "
        "`bq extract` to a GCS bucket you own.",
    }

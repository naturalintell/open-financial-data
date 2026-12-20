"""Fetch france-amf-bdif-regulated-information: AMF / DILA "Information financiere" (BDIF), France's OAM.

Opendatasoft dataset flux-amf-new-prod on info-financiere.gouv.fr holds one record per regulated-information
filing made by issuers on French markets (annual and half-year financial reports, universal registration
documents, voting-rights and buyback notices, major holdings, inside information, prospectus final terms)
with LEI, ISIN, issuer name, publication time and the document path on the DILA FTP mirror
(https://fr.ftp.opendatasoft.com/datadila/INFOFI/...), mostly PDF.

Layout: meta/YYYY.jsonl (record per filing), docs/<path as in fichierdecontenu_inf_fic_nom, / replaced by _>

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest filings and their documents (max 100 MB each; larger ones skipped)
  limit=None -> every year since 2000 plus an "other" file for null/odd dates: metadata export, then every document (resumable)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

DS = "https://info-financiere.gouv.fr/api/explore/v2.1/catalog/datasets/flux-amf-new-prod/"
MAX_DOC = 100 * 1024 * 1024


def _rows_text(text):
    return [json.loads(x) for x in text.splitlines() if x.strip()]


def _doc(row, out_dir):
    url = row.get("url_de_recuperation")
    name = row.get("fichierdecontenu_inf_fic_nom")
    if not url or not name:
        return None
    dest = out_dir / "docs" / name.replace("/", "_")
    if not dest.exists():
        try:
            res = http.download(url, dest, max_bytes=MAX_DOC)
            if res["truncated"]:  # never keep a cut-off file
                dest.unlink()
                return None
        except http.FetchError:
            return None
    return str(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        txt = http.get(DS + "exports/jsonl", params={"limit": limit, "order_by": "uin_dat_amf desc"}, timeout=180).text
        rows = _rows_text(txt)
        meta = out_dir / "meta" / "sample.jsonl"
        meta.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files = [str(meta)] + [p for p in (_doc(r, out_dir) for r in rows) if p]
        return {"files": files[:20], "records": len(rows), "notes": "%d newest filings, %d documents" % (len(rows), len(files) - 1)}
    # Partition on the emission date: uin_dat_amf is null on 86,567 of the 542,300 records, and
    # informationdeposee_inf_dat_emt is null on 15,982 more, so a final "other" file catches the
    # null and out-of-range dates (a few rows carry years such as 1915 or 2101).
    this_year = dt.date.today().year
    parts = [
        (str(y), 'informationdeposee_inf_dat_emt >= "%d-01-01" AND informationdeposee_inf_dat_emt < "%d-01-01"' % (y, y + 1))
        for y in range(this_year, 1999, -1)
    ]
    parts.append(
        (
            "other",
            'informationdeposee_inf_dat_emt IS NULL OR informationdeposee_inf_dat_emt < "2000-01-01" '
            'OR informationdeposee_inf_dat_emt >= "%d-01-01"' % (this_year + 1),
        )
    )
    for label, where in parts:
        meta = out_dir / "meta" / ("%s.jsonl" % label)
        if not meta.exists() or label in (str(this_year), "other"):
            http.download(DS + "exports/jsonl", meta, params={"where": where}, resume=False, timeout=600)
        for row in _rows_text(meta.read_text(encoding="utf-8")):
            _doc(row, out_dir)
            n += 1
        files.append(str(meta))
    return {"files": files[:20], "records": n, "notes": "%d filings" % n}

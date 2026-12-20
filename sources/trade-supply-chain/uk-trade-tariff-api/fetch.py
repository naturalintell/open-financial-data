"""Fetch uk-trade-tariff-api: the UK Global Tariff as the official DBT bulk CSV tables.

Official bulk route (OGL v3, keyless): https://data.api.trade.gov.uk/v1/datasets/uk-tariff-2021-01-01
Each version (v4.0.NNNN, new almost daily) is a full dump of 50 tables. This fetcher downloads the latest version's
content tables as CSV (commodities and descriptions, declarable-commodity measures with duties, geography, footnotes,
regulations, certificates, quotas, additional codes). It skips the internal bookkeeping tables (common-*), the
normalised relational copies of the measures (measures, measure-components, measure-conditions...) because
measures-on-declarable-commodities already joins them, and the ODS duplicates. The earlier version of this fetcher
walked the live JSON API (~16,800 requests of ~300 KB each, mostly repeated definitions); that route is still
documented in source.json but is no longer used.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N tables in TABLES, each cut at 1.5 MB (Range request)
  limit=None -> all curated tables in full (~0.5 GB), resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://data.api.trade.gov.uk/v1/datasets/uk-tariff-2021-01-01/"
SAMPLE_CAP = 1_500_000
TABLES = [
    "commodities",
    "commodity-descriptions",
    "measures-on-declarable-commodities",
    "measures-as-defined",
    "geo-areas",
    "geo-area-descriptions",
    "geo-area-memberships",
    "measure-types",
    "measure-type-series",
    "measure-actions",
    "measure-condition-codes",
    "footnotes",
    "footnote-descriptions",
    "footnote-types",
    "commodity-footnotes",
    "commodity-origins",
    "commodity-successors",
    "regulations",
    "regulation-groups",
    "regulation-amendments",
    "regulation-replacements",
    "regulation-suspensions",
    "certificates",
    "certificate-descriptions",
    "certificate-types",
    "additional-codes",
    "additional-code-descriptions",
    "additional-code-types",
    "quota-order-numbers",
    "quota-definitions",
    "quota-origins",
    "quota-origin-exclusions",
    "quota-associations",
    "quota-blockings",
    "quota-suspensions",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    versions = http.get_json(BASE + "versions", params={"format": "json"})["versions"]
    version = versions[0]["id"]
    files, truncated = [], 0
    tables = TABLES if limit is None else TABLES[:limit]
    for t in tables:
        dest = out_dir / ("%s-%s.csv" % (t, version))
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        url = "%sversions/%s/tables/%s/data?format=csv" % (BASE, version, t)
        r = http.download(url, dest, max_bytes=SAMPLE_CAP if limit is not None else None)
        truncated += 1 if r.get("truncated") else 0
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "version %s, %d tables%s" % (version, len(files), ", %d cut at 1.5 MB" % truncated if truncated else ""),
    }

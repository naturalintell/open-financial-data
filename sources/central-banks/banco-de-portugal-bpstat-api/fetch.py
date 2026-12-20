"""Fetch banco-de-portugal-bpstat-api: Banco de Portugal BPstat statistical database (JSON-stat REST API).

  GET https://bpstat.bportugal.pt/data/v1/domains?lang=EN                                      75 statistical domains
  GET https://bpstat.bportugal.pt/data/v1/domains/{domain}/datasets/?lang=EN                   datasets (cubes) with num_series
  GET https://bpstat.bportugal.pt/data/v1/domains/{domain}/datasets/{dataset}?lang=EN          JSON-stat 2.0 cube: series metadata + observation values,
        paged through extension.next_page (small cubes come in one page)
About 143 distinct datasets (172 listings, some filed under two domains) and 60,700 series: national and financial accounts, balance of payments, monetary and bank statistics, interest rates,
exchange rates, prices, public finance, corporate balance sheets (Central Balance Sheet Database), housing, payments. Keyless.

fetch(out_dir, limit=None)
  limit=N    -> catalogue plus N dataset pages (first pages of the smallest datasets)
  limit=None -> every page of every dataset (about 6,100 page requests); resumable per page
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://bpstat.bportugal.pt/data/v1"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    domains = http.get_json(BASE + "/domains", params={"lang": "EN"})
    datasets = {}
    for d in domains:
        try:
            r = http.get_json("%s/domains/%s/datasets/" % (BASE, d["id"]), params={"lang": "EN"})
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        for it in r.get("link", {}).get("item", []):
            ext = it.get("extension", {})
            datasets.setdefault(
                ext["id"],
                {
                    "dataset": ext["id"],
                    "domain": d["id"],
                    "domain_label": d.get("label"),
                    "label": it.get("label"),
                    "num_series": ext.get("num_series"),
                    "href": it["href"],
                },
            )
    cat = out_dir / "catalogue.json"
    cat.write_text(json.dumps({"domains": domains, "datasets": list(datasets.values())}, ensure_ascii=False), encoding="utf-8")
    files, n = [str(cat)], 0
    order = sorted(datasets.values(), key=lambda x: x["num_series"] or 0)
    for ds in order:
        url, page = ds["href"], 1
        while url:
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "sample: %d pages" % n}
            dest = out_dir / "pages" / ("%s_%s_%05d.json" % (ds["domain"], ds["dataset"], page))
            if dest.exists():
                data = json.loads(dest.read_text(encoding="utf-8"))
            else:
                data = http.get_json(url)
                dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            files.append(str(dest))
            n += 1
            url = (data.get("extension") or {}).get("next_page")
            page += 1
    return {"files": files, "records": n, "notes": "dataset pages (JSON-stat)"}

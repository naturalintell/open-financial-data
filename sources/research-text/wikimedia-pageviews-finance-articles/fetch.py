"""Fetch wikimedia-pageviews-finance-articles: daily human pageviews of English Wikipedia articles about finance.

Step 1: expand SEED_CATEGORIES (the category and its direct sub-categories) with the MediaWiki API
        into articles.json (ns 0 titles only).
Step 2: for each article one REST call returns the whole daily history since 2015-07-01
        (Pageviews API, agent=user, access=all-access) -> pageviews/<title>.csv  (date,views)

fetch(out_dir, limit=None)
  limit=N    -> sample: N articles spread across the list, last 400 days only
  limit=None -> every article, full history since 2015-07-01 (resumable: existing csv files are skipped)
"""

import csv
import datetime as dt
import json
import urllib.parse
from pathlib import Path

from ofd import http

MW = "https://en.wikipedia.org/w/api.php"
PV = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/%s/daily/%s/%s"
FIRST = "20150701"
SEED_CATEGORIES = [
    "Financial regulation",
    "Financial crises",
    "Banking",
    "Securities (finance)",
    "Central banks",
    "Monetary policy",
    "Financial markets",
    "Stock exchanges",
    "Investment banks",
    "Financial regulatory authorities",
    "Credit rating agencies",
    "Hedge funds",
    "Cryptocurrency",
    "Economic indicators",
    "Financial scandals",
    "Accounting standards",
    "Taxation in the United States",
    "Bond market",
    "Derivatives (finance)",
    "Insurance",
    "Consumer finance",
    "Mortgage",
    "Inflation",
    "Recessions",
    "Financial economics",
    "Corporate finance",
    "Securities regulation in the United States",
    "Banking in the United States",
    "Federal Reserve System",
    "Lobbying in the United States",
]


def _members(cat, kind):
    cont = {}
    while True:
        d = http.get_json(
            MW,
            params=dict(action="query", list="categorymembers", cmtitle="Category:" + cat, cmtype=kind, cmlimit=500, format="json", **cont),
        )
        for m in d["query"]["categorymembers"]:
            yield m["title"]
        if "continue" not in d:
            return
        cont = {"cmcontinue": d["continue"]["cmcontinue"]}


def articles(path, limit):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    titles, cats = set(), 0
    for c in SEED_CATEGORIES:
        subs = [c] + [t.split("Category:", 1)[1] for t in _members(c, "subcat")][:40]
        for sc in subs:
            titles.update(_members(sc, "page"))
            cats += 1
        if limit and len(titles) >= limit:
            break
    out = sorted(titles)
    path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    (out / "pageviews").mkdir(parents=True, exist_ok=True)
    arts = articles(out / "articles.json", limit)
    if limit:  # spread the sample over the whole list rather than the first few titles
        arts = arts[:: max(1, len(arts) // limit)][:limit]
    today = dt.date.today() - dt.timedelta(days=2)
    start = (today - dt.timedelta(days=400)).strftime("%Y%m%d") if limit else FIRST
    rows = n = 0
    files = [str(out / "articles.json")]
    for t in arts:
        dest = out / "pageviews" / (urllib.parse.quote(t.replace(" ", "_"), safe="") + ".csv")
        if dest.exists():
            continue
        title = urllib.parse.quote(t.replace(" ", "_"), safe="")
        try:
            d = http.get_json(PV % (title, start, today.strftime("%Y%m%d")))
        except http.FetchError as e:
            if e.status == 404:  # no recorded views in range
                continue
            raise
        with open(dest, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["article", "date", "views"])
            for it in d["items"]:
                w.writerow([t, it["timestamp"][:8], it["views"]])
        rows += len(d["items"])
        n += 1
        files.append(str(dest))
    return {"files": files[:20], "records": rows, "notes": "%d articles, %d article-days" % (n, rows)}

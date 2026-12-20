"""Fetch defillama-api: DefiLlama's free open API (no key) for DeFi analytics.

Saved files (raw JSON as served):
  protocols.json                 /protocols: every DeFi protocol (about 9,200): TVL by chain, category, audits, listing
  protocol/<slug>.json           /protocol/<slug>: description, history of TVL by chain and token, hacks, raises, links
  chains.json, chain_tvl.json    /v2/chains and /v2/historicalChainTvl
  stablecoins.json               stablecoins.llama.fi/stablecoins (circulating supply by chain, peg type, mechanism)
  stablecoin_chart_all.json      stablecoins.llama.fi/stablecoincharts/all
  stablecoin/<id>.json           stablecoins.llama.fi/stablecoin/<id>: per-chain circulating history and backing tokens
  pools.json                     yields.llama.fi/pools: about 15,000 yield pools with APY and TVL
  pool_chart/<pool>.json         yields.llama.fi/chart/<pool>: daily APY/TVL history
  overview_<dexs|fees|options|open-interest>.json   overview lists (no chart arrays)
  summary_<dexs|fees>/<slug>.json                   per-protocol volume / fees / revenue history
  hacks.json                     /hacks: exploit database (date, amount, technique, chain, description)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N protocols (taken from the middle of the TVL ranking, to avoid the 30 MB giants),
                N stablecoins, N pools, N dex and fee summaries; all list endpoints are fetched whole except
                the overviews, which are always requested without their embedded chart arrays.
  limit=None -> everything above for every protocol/stablecoin/pool (resumable; existing files skipped).
                About 12 GB of JSON, 30,000 requests.
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.llama.fi"
STABLE = "https://stablecoins.llama.fi"
YIELDS = "https://yields.llama.fi"
BIG = dict(timeout=240, retries=4)


def _save(url, dest, params=None, ok_missing=False):
    """Download url to dest unless it already exists. Returns parsed JSON or None."""
    dest = Path(dest)
    if dest.exists():
        return json.loads(dest.read_text(encoding="utf-8"))
    try:
        r = http.get(url, params=params, **BIG)
    except http.FetchError as e:
        if ok_missing and e.status in (400, 404, 402):
            return None
        raise
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r.content)
    return r.json()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0

    def top(name, url, params=None):
        nonlocal records
        dest = out_dir / name
        if limit is not None and dest.exists():
            dest.unlink()  # sample files are trimmed on disk, so never reuse them
        data = _save(url, dest, params)
        files.append(str(dest))
        n = len(data) if isinstance(data, list) else len((data or {}).get("data", data or {}))
        records += n
        if limit is not None:  # keep the sample small: store only the first 200 rows of each big list on disk
            small = json.loads(json.dumps(data))
            for holder, key in (
                ((small, None),)
                if isinstance(small, list)
                else (
                    (small, k) for k in ("data", "protocols", "peggedAssets") if isinstance(small, dict) and isinstance(small.get(k), list)
                )
            ):
                if key is None:
                    del holder[200:]
                else:
                    del holder[key][200:]
            dest.write_text(json.dumps(small), encoding="utf-8")
        return data

    protocols = top("protocols.json", API + "/protocols")
    top("chains.json", API + "/v2/chains")
    top("chain_tvl.json", API + "/v2/historicalChainTvl")
    top("hacks.json", API + "/hacks")
    stables = top("stablecoins.json", STABLE + "/stablecoins", {"includePrices": "true"})["peggedAssets"]
    top("stablecoin_chart_all.json", STABLE + "/stablecoincharts/all")
    pools = top("pools.json", YIELDS + "/pools")["data"]
    overviews = {}
    for kind in ("dexs", "fees", "options", "open-interest"):
        overviews[kind] = top(
            "overview_%s.json" % kind,
            API + "/overview/" + kind,
            {"excludeTotalDataChart": "true", "excludeTotalDataChartBreakdown": "true"},
        )

    if limit is None:
        plist, slist, pl = protocols, stables, pools
    else:
        mid = len(protocols) // 2
        plist, slist, pl = protocols[mid : mid + limit], stables[-limit:], pools[:limit]

    for p in plist:
        _save(API + "/protocol/" + p["slug"], out_dir / "protocol" / (p["slug"] + ".json"), ok_missing=True)
        files.append(str(out_dir / "protocol" / (p["slug"] + ".json")))
        records += 1
    for s in slist:
        _save(STABLE + "/stablecoin/" + str(s["id"]), out_dir / "stablecoin" / (str(s["id"]) + ".json"), ok_missing=True)
        files.append(str(out_dir / "stablecoin" / (str(s["id"]) + ".json")))
        records += 1
    for p in pl:
        _save(YIELDS + "/chart/" + p["pool"], out_dir / "pool_chart" / (p["pool"] + ".json"), ok_missing=True)
        files.append(str(out_dir / "pool_chart" / (p["pool"] + ".json")))
        records += 1
    for kind in ("dexs", "fees"):
        lst = overviews[kind].get("protocols", [])
        slugs = [x.get("slug") or x.get("module") for x in lst]
        slugs = [s for s in slugs if s]
        if limit is not None:
            slugs = slugs[len(slugs) // 2 : len(slugs) // 2 + limit]
        for slug in slugs:
            dest = out_dir / ("summary_" + kind) / (slug + ".json")
            _save(API + "/summary/%s/%s" % (kind, slug), dest, ok_missing=True)
            if dest.exists():
                files.append(str(dest))
                records += 1
    return {
        "files": files[:30],
        "records": records,
        "notes": "%d protocols, %d stablecoins, %d pools in the list endpoints" % (len(protocols), len(stables), len(pools)),
    }

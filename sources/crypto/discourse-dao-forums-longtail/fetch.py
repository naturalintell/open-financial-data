"""Fetch discourse-dao-forums-longtail: the Discourse forums of ~130 more crypto protocols and DAOs.

Construction (method "crawl", host list built by "join"): every Snapshot proposal carries a `discussion` URL. The hosts of
those URLs (1,332 distinct in 424,000 proposals) were probed for a Discourse /site/statistics.json or /about.json; 157
answered, 132 distinct once aliases (same counts under several names) and the 13 forums already in
crypto-dao-governance-forums are removed. SEED_HOSTS is that list. A full run re-discovers hosts from Snapshot
(proposals paged by created_lt) and probes new ones, so the list grows with Snapshot.

Per forum: /latest.json?page=N lists topics (30 per page); /raw/<topic_id>?page=K returns the markdown of all posts
(100 posts per page). Keyless, polite pacing from ofd.http.

fetch(out_dir, limit=None)
  limit=N   -> sample: the first N seed hosts that have 100-6000 posts, 3 newest topics each (raw markdown) plus statistics
  limit=None-> discovery, then every topic of every forum; resumable (existing raw files are skipped)
"""

import json
import re
import time
from pathlib import Path

from ofd import http

HUB = "https://hub.snapshot.org/graphql"
SEED_HOSTS = [
    "cavedao-fund.discourse.group",
    "community.galxe.org",
    "community.iotex.io",
    "community.radiant.capital",
    "community.radworks.org",
    "community.starknet.io",
    "community.venus.io",
    "community.ver.ax",
    "cybro.discourse.group",
    "dao.aavegotchi.com",
    "dao.arrowair.com",
    "dao.ownthedoge.com",
    "discourse.bitdao.io",
    "discourse.dappnode.io",
    "discourse.gooddollar.org",
    "discourse.metronome.io",
    "discourse.uma.xyz",
    "discuss.status.app",
    "dydx.forum",
    "fans.tokenpocket.pro",
    "forum.0xprotocol.org",
    "forum.across.to",
    "forum.aitv.gg",
    "forum.aladdin.club",
    "forum.ampleforth.org",
    "forum.aragon.org",
    "forum.assangedao.org",
    "forum.badger.finance",
    "forum.ceg.vote",
    "forum.celo.org",
    "forum.cow.fi",
    "forum.cryptex.finance",
    "forum.cryptoongoonz.com",
    "forum.decentraland.org",
    "forum.dhedge.org",
    "forum.diadata.org",
    "forum.dorg.tech",
    "forum.elixir.xyz",
    "forum.euler.finance",
    "forum.fuse.io",
    "forum.ghostsproject.com",
    "forum.giveth.io",
    "forum.gnosis-safe.io",
    "forum.gnosis.io",
    "forum.heyanon.ai",
    "forum.hifi.finance",
    "forum.k9finance.com",
    "forum.kleros.io",
    "forum.kong.land",
    "forum.livepeer.org",
    "forum.lxdao.io",
    "forum.mantle.xyz",
    "forum.moonwell.fi",
    "forum.morpho.org",
    "forum.mux.network",
    "forum.mythos.foundation",
    "forum.nftx.org",
    "forum.noon.capital",
    "forum.opencampus.xyz",
    "forum.opium.network",
    "forum.pact.foundation",
    "forum.pancakeswap.finance",
    "forum.pantherprotocol.io",
    "forum.pokt.network",
    "forum.premia.finance",
    "forum.protein.xyz",
    "forum.pstake.finance",
    "forum.rare.xyz",
    "forum.reserve.org",
    "forum.sandboxdao.com",
    "forum.shapeshift.com",
    "forum.sky.money",
    "forum.soon.foundation",
    "forum.space.id",
    "forum.ssv.network",
    "forum.starlay.finance",
    "forum.superfluid.org",
    "forum.symm.io",
    "forum.telcoin.org",
    "forum.thegraph.com",
    "forum.thena.fi",
    "forum.threshold.network",
    "forum.tokenlon.im",
    "forum.treasure.lol",
    "forum.truefi.io",
    "forum.unore.io",
    "forums.derive.xyz",
    "gov.1inch.io",
    "gov.bancor.network",
    "gov.banksocial.io",
    "gov.blackpool.finance",
    "gov.ethenafoundation.com",
    "gov.fluid.io",
    "gov.forta.network",
    "gov.frax.finance",
    "gov.gmx.io",
    "gov.goldfinch.finance",
    "gov.hashflow.com",
    "gov.idle.finance",
    "gov.kuma.bond",
    "gov.magpiexyz.io",
    "gov.parallel.best",
    "gov.paraswap.network",
    "gov.proofofhumanity.id",
    "gov.reformdao.com",
    "gov.renzoprotocol.com",
    "gov.ribbon.finance",
    "gov.saffron.finance",
    "gov.silo.finance",
    "gov.spectra.finance",
    "gov.stakedao.org",
    "gov.thx.network",
    "gov.vesper.finance",
    "gov.vitadao.com",
    "gov.yearn.fi",
    "gov.yieldnest.finance",
    "governance.bim.finance",
    "governance.cartesi.io",
    "governance.ether.fi",
    "governance.originprotocol.com",
    "governance.puffer.fi",
    "governance.usd.ai",
    "governance.walletconnect.network",
    "governance.worldlibertyfinancial.com",
    "horizen.discourse.group",
    "hub.regencoordination.xyz",
    "pikudao.discourse.group",
    "talk.stake.link",
    "unicef.tomars.co",
    "www.comp.xyz",
    "ztx.discourse.group",
    "zyfai.discourse.group",
]
ALREADY = {
    "ethresear.ch",
    "ethereum-magicians.org",
    "gov.uniswap.org",
    "governance.aave.com",
    "forum.arbitrum.foundation",
    "gov.optimism.io",
    "research.lido.fi",
    "discuss.ens.domains",
    "forum.balancer.fi",
    "gov.gitcoin.co",
    "forum.polygon.technology",
    "forum.cosmos.network",
    "forum.celestia.org",
}
SKIP = re.compile(
    r"discord|t\.me|telegram|twitter|x\.com|google|reddit|youtube|notion|github|snapshot\.org|medium|mirror\.xyz|"
    r"substack|ipfs|localhost|\.local|commonwealth|common\.xyz|docs\."
)


def stats(host):
    for path in ("/site/statistics.json", "/about.json"):
        try:
            d = http.get_json("https://%s%s" % (host, path), timeout=20, retries=1)
        except Exception:
            continue
        if path.startswith("/site"):
            if d.get("topics_count") is not None:
                return {"topics": d.get("topics_count"), "posts": d.get("posts_count")}
        else:
            s = (d.get("about") or {}).get("stats") or {}
            if s.get("topic_count") is not None:
                return {"topics": s.get("topic_count"), "posts": s.get("post_count")}
    return None


def discover(max_pages):
    """Hosts in Snapshot proposal `discussion` URLs."""
    hosts, lt = {}, int(time.time()) + 10
    for _ in range(max_pages):
        q = '{proposals(first:1000,where:{created_lt:%d},orderBy:"created",orderDirection:desc){created discussion}}' % lt
        rows = http.get(HUB, json_body={"query": q}, timeout=120).json()["data"]["proposals"]
        if not rows:
            break
        for p in rows:
            m = re.match(r"https?://([^/]+)", p.get("discussion") or "")
            if m:
                hosts[m.group(1).lower()] = hosts.get(m.group(1).lower(), 0) + 1
        lt = rows[-1]["created"]
    return hosts


def topic_ids(host, max_pages):
    ids = []
    for page in range(max_pages):
        try:
            d = http.get_json("https://%s/latest.json" % host, params={"page": page, "order": "created"}, timeout=40)
        except http.FetchError:
            break
        ts = d.get("topic_list", {}).get("topics", [])
        if not ts:
            break
        ids += [(t["id"], t.get("posts_count", 1)) for t in ts]
    return ids


def raw_topic(host, tid, posts, dest):
    parts = []
    for page in range(1, max(1, (posts + 99) // 100) + 1):
        try:
            parts.append(http.get_text("https://%s/raw/%d" % (host, tid), params={"page": page} if page > 1 else None, timeout=40))
        except http.FetchError:
            break
    if parts:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("\n".join(parts), encoding="utf-8")
    return bool(parts)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nt = [], 0
    hosts = list(SEED_HOSTS)
    stat_all = {}
    if limit is None:
        found = discover(500)
        for h in found:
            if h not in hosts and h not in ALREADY and not SKIP.search(h) and found[h] >= 2:
                if stats(h):
                    hosts.append(h)
    sel = []
    for h in hosts:
        s = stats(h)
        if not s:
            continue
        stat_all[h] = s
        if limit is not None:
            if not (100 <= (s["posts"] or 0) <= 6000) or len(sel) >= limit:
                continue
        sel.append(h)
        if limit is not None and len(sel) >= limit:
            break
    (out_dir / "statistics.json").write_text(json.dumps(stat_all, indent=1), encoding="utf-8")
    files.append("statistics.json")
    for h in sel:
        ids = topic_ids(h, 1 if limit is not None else 2000)
        if limit is not None:
            ids = ids[:3]
        for tid, posts in ids:
            dest = out_dir / h / "raw" / ("%d.txt" % tid)
            if dest.exists():
                files.append(str(dest.relative_to(out_dir)))
                continue
            if raw_topic(h, tid, posts, dest):
                files.append(str(dest.relative_to(out_dir)))
                nt += 1
    return {"files": files, "records": nt, "notes": "%d forums probed, %d crawled, %d topics written" % (len(stat_all), len(sel), nt)}

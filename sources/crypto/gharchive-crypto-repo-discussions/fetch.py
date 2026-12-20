"""Fetch gharchive-crypto-repo-discussions: issue, pull-request and review text of crypto repositories, cut out of GH Archive.

Construction (method "extract"): GH Archive publishes every public GitHub event as one gzipped JSON-lines file
per hour (https://data.gharchive.org/YYYY-MM-DD-H.json.gz, 2011 to now). This fetcher
  1. builds an allowlist of GitHub owners: the `github` field of every protocol in the DefiLlama protocol list
     (https://api.llama.fi/protocols, ~1,700 owners) plus a fixed list of chain, client and tooling owners;
  2. streams each hourly file and keeps only IssuesEvent, IssueCommentEvent, PullRequestEvent,
     PullRequestReviewEvent and PullRequestReviewCommentEvent whose repository owner is on the list, drops bot
     authors, and writes {type, repo, created_at, user, number, title, body} lines.

fetch(out_dir, limit=None)
  limit=N   -> sample mode: N hours spread over 2021-2025, and only the first 3 MB of each (gzip stream head)
  limit=None-> every hour from START to the latest published hour; resumable (finished hours are skipped);
               one output file per day.
"""

import datetime as dt
import json
import zlib
from pathlib import Path

from ofd import http

START = dt.datetime(2015, 1, 1)
PROTOCOLS_URL = "https://api.llama.fi/protocols"
BASE = "https://data.gharchive.org/%s.json.gz"
SAMPLE_HEAD = 3 * 1024 * 1024
SAMPLE_HOURS = [
    "2021-11-15-12",
    "2022-03-14-16",
    "2023-06-15-12",
    "2024-09-10-14",
    "2025-06-16-12",
    "2025-02-11-18",
    "2022-09-20-13",
    "2023-11-08-15",
]

CORE_OWNERS = """ethereum bitcoin bitcoin-core paradigmxyz foundry-rs openzeppelin ethers-io nomicfoundation solana-labs
anza-xyz cosmos paritytech input-output-hk cardano-foundation lightningnetwork lightninglabs blockstream ethereum-optimism
offchainlabs matter-labs starkware-libs consensys sigp prysmaticlabs flashbots safe-global uniswap aave compound-finance
makerdao sky-ecosystem lidofinance curvefi synthetixio ensdomains eth-infinitism eigenlayer layr-labs base-org bnb-chain
aptos-labs mystenlabs smartcontractkit wevm hyperledger zcash monero-project ava-labs algorand stellar xrplf ripple
0xpolygon scroll-tech taikoxyz tendermint informalsystems osmosis-labs near the-graph graphprotocol ethereum-lists
ethereum-magicians eth-clients status-im ethpandaops erigontech ledgerhq trezor btcpayserver bitcoinj ethereumclassic
paradigm-xyz a16z uma across-protocol 1inch sushiswap balancer yearn convex-eth pendle-finance gmx-io dydxprotocol
bitcoin-wallet litecoin-project dogecoin hyperledger-labs polkadot-js w3f""".split()


def _hours(limit):
    if limit is not None:
        return SAMPLE_HOURS[:limit]
    now = dt.datetime.utcnow() - dt.timedelta(hours=3)
    t, out = START, []
    while t <= now:
        out.append("%s-%d" % (t.strftime("%Y-%m-%d"), t.hour))
        t += dt.timedelta(hours=1)
    return out


def _owners():
    owners = set(CORE_OWNERS)
    for p in http.get_json(PROTOCOLS_URL):
        for g in p.get("github") or []:
            owners.add(str(g).lower())
    return owners


def _text(ev):
    t, p = ev.get("type"), ev.get("payload") or {}
    try:
        if t == "IssueCommentEvent":
            c = p["comment"]
            return c.get("user"), p["issue"]["number"], "", c.get("body")
        if t == "IssuesEvent":
            i = p["issue"]
            return i.get("user"), i["number"], i.get("title") or "", i.get("body")
        if t == "PullRequestEvent":
            i = p["pull_request"]
            return i.get("user"), i["number"], i.get("title") or "", i.get("body")
        if t == "PullRequestReviewEvent":
            r = p["review"]
            return r.get("user"), p["pull_request"]["number"], "", r.get("body")
        if t == "PullRequestReviewCommentEvent":
            c = p["comment"]
            return c.get("user"), p["pull_request"]["number"], "", c.get("body")
    except (KeyError, TypeError):
        pass
    return None


def _lines(path, truncated):
    """Stream-decompress a (possibly truncated) .json.gz file in 1 MB chunks and yield JSON lines."""
    d = zlib.decompressobj(31)
    tail = b""
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            try:
                data = d.decompress(chunk)
            except zlib.error:
                return
            parts = (tail + data).split(b"\n")
            tail = parts.pop()
            for ln in parts:
                if ln:
                    yield ln
    if tail and not truncated:
        yield tail


def _process(hour, path, truncated, owners, seen_types):
    rows = []
    for ln in _lines(path, truncated):
        try:
            ev = json.loads(ln)
        except ValueError:
            continue
        if ev.get("type") not in (
            "IssuesEvent",
            "IssueCommentEvent",
            "PullRequestEvent",
            "PullRequestReviewEvent",
            "PullRequestReviewCommentEvent",
        ):
            continue
        repo = (ev.get("repo") or {}).get("name", "")
        if repo.split("/")[0].lower() not in owners:
            continue
        got = _text(ev)
        if not got:
            continue
        user, number, title, body = got
        login = (user or {}).get("login") or (ev.get("actor") or {}).get("login", "")
        if login.endswith("[bot]") or "bot" == login.lower()[-3:] or not (title or body):
            continue
        rows.append(
            {
                "type": ev["type"],
                "repo": repo,
                "created_at": ev.get("created_at"),
                "user": login,
                "number": number,
                "title": title,
                "body": body or "",
            }
        )
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    owners = _owners()
    files, n, scanned = [], 0, 0
    for hour in _hours(limit):
        day = hour.rsplit("-", 1)[0]
        marker = out_dir / ("done_" + hour)
        if limit is None and marker.exists():
            continue
        tmp = out_dir / ("tmp_" + hour + ".json.gz")
        try:
            info = http.download(BASE % hour, tmp, max_bytes=None if limit is None else SAMPLE_HEAD, timeout=300)
        except http.FetchError as e:
            if e.status == 404:  # hour not published (yet) or missing from the archive
                continue
            raise
        try:
            rows = _process(hour, tmp, info["truncated"], owners, None)
        finally:
            tmp.unlink(missing_ok=True)
        scanned += 1
        dest = out_dir / (day + ".jsonl")
        with open(dest, "a", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        if limit is None:
            marker.write_text("ok")
        n += len(rows)
        if dest.name not in files:
            files.append(dest.name)
    return {
        "files": files,
        "records": n,
        "notes": "%d hourly files scanned, %d owners on the allowlist, %d crypto records kept" % (scanned, len(owners), n),
    }

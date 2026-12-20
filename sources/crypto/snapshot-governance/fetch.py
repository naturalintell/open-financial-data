"""Fetch snapshot-governance: Snapshot.org DAO governance, via the keyless GraphQL hub.

hub.snapshot.org/graphql serves every off-chain governance space and proposal used by DAOs and DeFi
protocols (Uniswap, Aave, ENS, Arbitrum, Lido, Curve...). Saved files:
  spaces.jsonl      one row per space (DAO): name, about, network, categories, followers, proposal/vote counts, strategies
  proposals.jsonl   one row per proposal: title, body (markdown), choices, start/end, state, author, scores, quorum
  votes.jsonl       (optional) one row per vote: voter, voting power, choice, reason text

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first 3 pages of N spaces (up to 1,000 each: only the first page), the newest N proposals,
                and the votes of the 2 newest proposals that have any
  limit=None -> all spaces, all proposals (paged backwards by `created`; resumable by re-running, the file is rewritten),
                and votes only if OFD_SNAPSHOT_VOTES=1 is set in .env (about 100M+ rows; large)
"""

import json
import time
from pathlib import Path

from ofd import config, http

HUB = "https://hub.snapshot.org/graphql"
PAGE = 1000
SPACE_FIELDS = "id name about network symbol private verified categories members admins moderators followersCount proposalsCount votesCount activeProposals created website twitter github terms domain"
PROP_FIELDS = (
    "id title body discussion choices start end snapshot state author created updated type network symbol "
    "quorum quorumType privacy plugins scores scores_total scores_state votes flagged space { id name }"
)
VOTE_FIELDS = "id voter vp vp_state choice reason created proposal { id }"


def gql(query):
    return http.get(HUB, json_body={"query": query}, retries=5, timeout=120).json()


def _spaces(fh, limit):
    n, skip = 0, 0
    while True:
        size = PAGE if limit is None else min(PAGE, limit)
        data = gql('{ spaces(first:%d, skip:%d, orderBy:"created", orderDirection:desc) { %s } }' % (size, skip, SPACE_FIELDS))
        rows = (data.get("data") or {}).get("spaces") or []
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        n += len(rows)
        skip += len(rows)
        if len(rows) < size or limit is not None or skip >= 5000:
            break
    # the hub caps skip at 5000: continue by created timestamp for the remaining older spaces
    if limit is None and rows:
        lt = rows[-1]["created"]
        while True:
            data = gql(
                '{ spaces(first:%d, where:{created_lt:%d}, orderBy:"created", orderDirection:desc) { %s } }' % (PAGE, lt, SPACE_FIELDS)
            )
            rows = (data.get("data") or {}).get("spaces") or []
            if not rows:
                break
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += len(rows)
            lt = rows[-1]["created"]
    return n


def _proposals(fh, limit):
    n, lt, seen = 0, int(time.time()) + 3600, []
    while True:
        size = PAGE if limit is None else min(PAGE, limit - n)
        data = gql(
            '{ proposals(first:%d, where:{created_lt:%d}, orderBy:"created", orderDirection:desc) { %s } }' % (size, lt, PROP_FIELDS)
        )
        rows = (data.get("data") or {}).get("proposals") or []
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            seen.append((r["id"], r.get("votes") or 0))
        n += len(rows)
        if not rows or (limit is not None and n >= limit):
            break
        lt = rows[-1]["created"]
    return n, seen


def _votes(fh, proposal_ids):
    n = 0
    for pid in proposal_ids:
        skip = 0
        while True:
            data = gql(
                '{ votes(first:%d, skip:%d, where:{proposal:"%s"}, orderBy:"created", orderDirection:asc) { %s } }'
                % (PAGE, skip, pid, VOTE_FIELDS)
            )
            rows = (data.get("data") or {}).get("votes") or []
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += len(rows)
            skip += len(rows)
            if len(rows) < PAGE or skip >= 5000:  # the hub rejects skip > 5000; bigger proposals need the created_gt cursor
                break
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    with open(out_dir / "spaces.jsonl", "w", encoding="utf-8") as fh:
        ns = _spaces(fh, limit)
    files.append(str(out_dir / "spaces.jsonl"))
    with open(out_dir / "proposals.jsonl", "w", encoding="utf-8") as fh:
        npr, ids = _proposals(fh, limit)
    files.append(str(out_dir / "proposals.jsonl"))
    nv = 0
    if limit is not None or config.get("OFD_SNAPSHOT_VOTES") == "1":
        with open(out_dir / "votes.jsonl", "w", encoding="utf-8") as fh:
            nv = _votes(fh, [i for i, v in ids if v > 0][:2] if limit is not None else [i for i, v in ids if v > 0])
        files.append(str(out_dir / "votes.jsonl"))
    return {"files": files, "records": ns + npr + nv, "notes": "%d spaces, %d proposals, %d votes" % (ns, npr, nv)}

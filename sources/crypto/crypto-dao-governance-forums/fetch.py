"""Fetch crypto-dao-governance-forums: public Discourse forums where Ethereum and DeFi governance is debated.

Sites (all Discourse, keyless JSON): ethresear.ch, ethereum-magicians.org, gov.uniswap.org, governance.aave.com,
forum.arbitrum.foundation, gov.optimism.io, research.lido.fi, discuss.ens.domains, forum.balancer.fi,
gov.gitcoin.co, forum.polygon.technology, forum.cosmos.network, forum.celestia.org.
Per site it saves:
  <site>/statistics.json   /site/statistics.json (topic and post counts)
  <site>/topics.jsonl      every topic from /latest.json?order=created (title, category, tags, counts, dates)
  <site>/raw/<id>.txt      /raw/<topic id>: all posts of the topic as raw markdown, "user | date | #n" headers

fetch(out_dir, limit=None)
  limit=N    -> sample mode: statistics of every site, then for ethresear.ch and gov.uniswap.org the first topic page and the raw text of
                the N newest topics
  limit=None -> every topic of every site (resumable: topics.jsonl rewritten, raw files skipped when present).
                About 28,000 topics, 570,000 posts; calls are paced at 0.7 s to respect Discourse rate limits.
"""

import json
import re
import time
from pathlib import Path

from ofd import http

SITES = [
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
]
PACE = 0.7
SAMPLE_SITES = ("ethresear.ch", "gov.uniswap.org")
_last = [0.0]


def _get(url, params=None, as_json=True):
    wait = _last[0] + PACE - time.time()
    if wait > 0:
        time.sleep(wait)
    try:
        r = http.get(url, params=params, retries=6, timeout=90)
    finally:
        _last[0] = time.time()
    return r.json() if as_json else r.text


def _topics(site, limit):
    page, out = 0, []
    while True:
        data = _get("https://%s/latest.json" % site, {"order": "created", "ascending": "false", "page": page, "no_definitions": "true"})
        rows = (data.get("topic_list") or {}).get("topics") or []
        out.extend(rows)
        if not rows or (limit is not None and len(out) >= limit):
            break
        page += 1
    return out[:limit] if limit is not None else out


def _raw(site, tid, highest):
    """All posts of one topic as raw markdown. /raw/<id>?page=N serves about 100 posts per page."""
    parts, page = [], 1
    while page <= 100:
        try:
            txt = _get("https://%s/raw/%d" % (site, tid), {"page": page}, as_json=False)
        except http.FetchError as e:
            if e.status in (403, 404) and page == 1:
                return None  # private or deleted topic
            if e.status in (403, 404):
                break
            raise
        nums = [int(x) for x in re.findall(r"\| #(\d+)\n", txt)]
        if not nums:
            break
        parts.append(txt)
        if nums[-1] >= (highest or 1):
            break
        page += 1
    return "\n".join(parts) if parts else None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n_topics, n_raw = [], 0, 0
    for site in SITES:
        d = out_dir / site
        d.mkdir(parents=True, exist_ok=True)
        stats = _get("https://%s/site/statistics.json" % site)
        (d / "statistics.json").write_text(json.dumps(stats), encoding="utf-8")
        files.append(str(d / "statistics.json"))
        if limit is not None and site not in SAMPLE_SITES:
            continue
        topics = _topics(site, limit)
        with open(d / "topics.jsonl", "w", encoding="utf-8") as fh:
            for t in topics:
                fh.write(json.dumps(t, ensure_ascii=False) + "\n")
        files.append(str(d / "topics.jsonl"))
        n_topics += len(topics)
        for t in topics:
            dest = d / "raw" / ("%d.txt" % t["id"])
            if not dest.exists():
                txt = _raw(site, t["id"], t.get("highest_post_number") or t.get("posts_count"))
                if txt is None:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(txt, encoding="utf-8")
            files.append(str(dest))
            n_raw += 1
    return {"files": files[:40], "records": n_topics, "notes": "%d topics listed, %d raw topic texts saved" % (n_topics, n_raw)}

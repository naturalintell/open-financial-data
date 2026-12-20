"""Fetch crypto-protocol-llms-txt-docs: whole documentation sites of crypto protocols, exchanges and chains from their llms-full.txt.

Construction (method "crawl", list built by "join"): the DefiLlama protocol list (https://api.llama.fi/protocols, ~9,200 protocols,
each with a website `url`) is the host list. Documentation platforms (GitBook, Mintlify, Docusaurus plugins, Fern, ReadMe) publish
the entire docs site as one markdown file at /llms-full.txt (an index at /llms.txt), so no HTML crawl is needed. For each
website host H the fetcher tries docs.H, H, in that order, for /llms-full.txt and then /llms.txt, keeps the first plain-text
answer (HTML answers are rejected: many sites return their homepage for unknown paths).

fetch(out_dir, limit=None)
  limit=N    -> sample: the N protocols with the highest TVL (default 15); files capped at 2 MB each
  limit=None -> every protocol, files capped at 25 MB each; resumable (existing files skipped)
"""

import urllib.parse
from pathlib import Path

from ofd import http

PROTOCOLS = "https://api.llama.fi/protocols"
PATHS = ("/llms-full.txt", "/llms.txt")


def hosts():
    best = {}
    for p in http.get_json(PROTOCOLS):
        u = p.get("url") or ""
        h = urllib.parse.urlparse(u).netloc.lower()
        if h.startswith("www."):
            h = h[4:]
        if h and "." in h:
            best[h] = max(best.get(h, 0), p.get("tvl") or 0)
    return sorted(best, key=lambda h: -best[h])


def try_get(url, cap):
    try:
        r = http.get(url, max_bytes=cap, timeout=20, retries=1)
    except http.FetchError:
        return None
    ct = r.headers.get("content-type", "").lower()
    head = r.content[:200].lstrip()
    if r.status != 200 or "html" in ct or head[:1] == b"<" or len(r.content) < 200:
        return None
    return r


def follow_parts(first, cap, max_parts=80):
    """GitBook paginates big sites: a header line `> Next part: <url>` points at the next chunk."""
    import re

    body, cur = first.content, first
    for _ in range(max_parts):
        m = re.search(rb"> Next part: (\S+)", cur.content[:600])
        if not m:
            break
        nxt = try_get(m.group(1).decode(), cap)
        if not nxt:
            break
        body += b"\n" + nxt.content
        cur = nxt
    return body


def _write(dest, data):
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)  # a crash never leaves a half file that a rerun would treat as finished


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = 2_000_000 if limit is not None else 25_000_000
    hs = hosts()[: (limit if limit is not None else None)]
    files, nfull, nidx, tried = [], 0, 0, 0
    for h in hs:
        tried += 1
        dest_full, dest_idx = out_dir / (h + ".llms-full.txt"), out_dir / (h + ".llms.txt")
        if dest_full.exists() or dest_idx.exists():
            files.append((dest_full if dest_full.exists() else dest_idx).name)
            continue
        got_full = got_idx = None
        for base in ("https://docs." + h, "https://" + h):
            got_full = got_full or try_get(base + PATHS[0], cap)
            if got_full:
                break
        if got_full:
            _write(dest_full, follow_parts(got_full, cap))
            files.append(dest_full.name)
            nfull += 1
            continue
        for base in ("https://docs." + h, "https://" + h):
            got_idx = got_idx or try_get(base + PATHS[1], cap)
            if got_idx:
                break
        if got_idx:
            _write(dest_idx, got_idx.content)
            files.append(dest_idx.name)
            nidx += 1
    return {
        "files": files,
        "records": nfull + nidx,
        "notes": "%d hosts tried, %d with llms-full.txt, %d with only llms.txt" % (tried, nfull, nidx),
    }

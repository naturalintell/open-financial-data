"""Fetch fca-handbook: the FCA Handbook through the FCA's official Handbook API (free account and API token required).

The handbook.fca.org.uk website is an Angular single-page app with no server-rendered text, and its data comes from
https://api.handbook.fca.org.uk, which answers {"detail":"Not authenticated"} without a token. The FCA launched the API in 2026,
free to use for anyone with a registered account on handbook.fca.org.uk; the API serves the current Handbook only.

This fetcher saves, once a token is configured:
  openapi.json                   the API's own OpenAPI description (the exact endpoint list and auth header scheme)
  api/<path>.json                the response of every parameter-free GET endpoint in openapi.json
NOT a complete full-run implementation: walking the parameterised endpoints (module / chapter / section) needs the real
openapi.json, which only a registered user can read. UNTESTED because no token exists on this machine. The Terms (clause 35.3)
forbid crawling the website outside the API, so the sitemap is deliberately not fetched. Adjust _headers() if openapi.json
says the auth scheme is not a Bearer token.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: openapi.json and the first N parameter-free endpoints
  limit=None -> the same parameter-free endpoints (the parameterised walk is not written yet; see the note above)
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://api.handbook.fca.org.uk"


def _headers(token):
    return {"Authorization": "Bearer " + token, "Accept": "application/json"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    token = config.require(
        "FCA_HANDBOOK_API_TOKEN", "Free FCA Handbook API token: https://handbook.fca.org.uk/handbook-api (register a free account first)."
    )
    spec_path = out_dir / "openapi.json"
    spec = http.get_json(API + "/openapi.json", headers=_headers(token))
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    files, n = [str(spec_path)], 0
    for path, ops in sorted(spec.get("paths", {}).items()):
        if "{" in path or "get" not in ops:
            continue
        if limit is not None and n >= limit:
            break
        dest = out_dir / "api" / (path.strip("/").replace("/", "_") + ".json")
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(http.get(API + path, headers=_headers(token), timeout=180).content)
        files.append(str(dest))
        n += 1
    return {
        "files": files[:20],
        "records": n,
        "notes": "openapi.json plus %d parameter-free endpoints saved; parameterised walk not implemented (needs the spec)" % n,
    }

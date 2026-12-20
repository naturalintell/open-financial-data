"""Fetch ethbeat-l2beat: ETHBEAT (formerly L2BEAT) layer-2, bridge, privacy and DeFi risk analytics.

L2BEAT renamed itself ETHBEAT (https://ethbeat.org/l2beat-is-now-ethbeat). The old l2beat.com/api/scaling
endpoints are disallowed in robots.txt and shut down on 15 Dec 2026, so this fetcher uses only the documented
public API (https://api.ethbeat.org/docs, OpenAPI at /openapi, no key) and the markdown pages that
https://ethbeat.org/llms.txt publishes for machines.

Saved files:
  api/projects.json, interop_protocols.json, interop_chains.json, defi_projects.json, tvs_all.json, activity_all.json
  api/project/<id>.json, contracts/<id>.json, tokens/<id>.json, tvs/<id>.json, activity/<id>.json
  md/<section>/<slug>.md   scaling projects, interop protocols, privacy protocols, zk-catalog, defi projects
  md/_index/*.md           the summary pages that list them, plus llms.txt

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N projects for the API and N pages per markdown section
  limit=None -> every project, every markdown page (resumable: existing files skipped)
"""

import json
import re
import time
from pathlib import Path

from ofd import http

API = "https://api.ethbeat.org/v1"
SITE = "https://ethbeat.org/"
PACE = 0.4
_last = [0.0]
INDEXES = [
    "layer2s/summary.md",
    "interop/summary.md",
    "privacy/summary.md",
    "zk-catalog.md",
    "defi/liquid-staking.md",
    "ossification.md",
    "llms.txt",
]
LINK = re.compile(
    r"\]\(https://ethbeat\.org/((?:layer2s/projects|privacy/projects|interop/protocols|defi/projects|zk-catalog|tokens)/[^)\s#]+)\)"
)


def _get(url, params=None, as_json=True):
    wait = _last[0] + PACE - time.time()
    if wait > 0:
        time.sleep(wait)
    try:
        r = http.get(url, params=params, retries=6, timeout=120)
    finally:
        _last[0] = time.time()
    return r.json() if as_json else r.text


def _save_json(dest, url, params=None):
    if not dest.exists():
        data = _get(url, params)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return dest


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n = [], 0
    for name, path, params in [
        ("projects", "/projects", None),
        ("interop_protocols", "/interop/protocols", None),
        ("interop_chains", "/interop/chains", None),
        ("defi_projects", "/defi/projects", None),
        ("tvs_all", "/tvs", {"range": "max"}),
        ("activity_all", "/activity", {"range": "max"}),
    ]:
        dest = _save_json(out_dir / "api" / (name + ".json"), API + path, params)
        files.append(str(dest))
    projects = json.loads((out_dir / "api" / "projects.json").read_text(encoding="utf-8"))
    plist = [p for p in projects if not p.get("isArchived") and p.get("tvs")][:limit] if limit is not None else projects
    for p in plist:
        pid = p["id"]
        for sub, url, params in [
            ("project", "/project/%s" % pid, None),
            ("contracts", "/project/%s/contracts" % pid, None),
            ("tokens", "/project/%s/tokens" % pid, None),
            ("tvs", "/tvs/%s" % pid, {"range": "max"}),
            ("activity", "/activity/%s" % pid, {"range": "max"}),
        ]:
            try:
                files.append(str(_save_json(out_dir / "api" / sub / (pid + ".json"), API + url, params)))
                n += 1
            except http.FetchError as e:
                if e.status not in (400, 404):
                    raise
    pages = {}
    for idx in INDEXES:
        dest = out_dir / "md" / "_index" / idx.replace("/", "_")
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(_get(SITE + idx, as_json=False), encoding="utf-8")
        files.append(str(dest))
        for m in LINK.finditer(dest.read_text(encoding="utf-8")):
            pages.setdefault(m.group(1).split("/")[0], []).append(m.group(1))
    for section, paths in sorted(pages.items()):
        uniq = sorted(set(paths))
        for rel in uniq[:limit] if limit is not None else uniq:
            dest = out_dir / "md" / (rel.replace("/", "__") + ".md")
            if not dest.exists():
                try:
                    dest.write_text(_get(SITE + rel + ".md", as_json=False), encoding="utf-8")
                except http.FetchError as e:
                    if e.status in (400, 404):
                        continue
                    raise
            files.append(str(dest))
            n += 1
    return {"files": files[:40], "records": n, "notes": "%d projects in API, %d JSON/markdown documents" % (len(projects), n)}

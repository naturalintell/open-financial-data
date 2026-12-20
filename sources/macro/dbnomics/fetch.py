"""Fetch dbnomics: DBnomics (db.nomics.world), the open aggregator that mirrors time series from ~94 statistical providers
(IMF, World Bank, OECD, Eurostat, ECB, BIS, national statistics offices, central banks, ...) into one uniform JSON model.

DBnomics publishes every provider as a public git repository of converted data on its GitLab (group dbnomics-json-data, one repo
{provider}-json-data holding {dataset}/dataset.json + {dataset}/series.jsonl) and exposes GitLab's archive endpoint, so one request
per provider returns the entire provider as a tar.gz. This is the route DBnomics itself recommends for bulk use (the REST API at
api.db.nomics.world/v22 pages 1,000 series at a time and would need millions of calls).

Saved files:
  providers.json                    the provider catalogue from api.db.nomics.world/v22/providers
  repos.json                        the dbnomics-json-data repository list (GitLab API)
  {provider}-json-data.tar.gz       full archive of one provider (full run)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N providers of a priority list, each archive cut after 4 MB (truncated tar.gz,
                still readable up to the cut: `gunzip -c f | tar -x` stops at the end of the partial file)
  limit=None -> every provider archive, whole. Resumable (existing archives are skipped); archives are generated on demand by
                GitLab so they cannot be range-resumed: a broken download restarts that provider.
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.db.nomics.world/v22"
GITLAB = "https://git.nomics.world"
GROUP = "dbnomics-json-data"
PRIORITY = ["imf", "wb", "oecd", "eurostat", "ecb", "bis", "ons", "fred", "unctad", "ilo"]
SAMPLE_BYTES = 4_000_000


def _repos():
    repos, page = [], 1
    while True:
        batch = http.get_json("%s/api/v4/groups/%s/projects" % (GITLAB, GROUP), params={"per_page": 100, "page": page, "simple": "true"})
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    providers = http.get_json(API + "/providers")["providers"]["docs"]
    (out_dir / "providers.json").write_text(json.dumps(providers, ensure_ascii=False), encoding="utf-8")
    repos = _repos()
    (out_dir / "repos.json").write_text(json.dumps(repos, ensure_ascii=False), encoding="utf-8")
    names = sorted(
        (r["path"] for r in repos if r["path"].endswith("-json-data")),
        key=lambda n: (PRIORITY.index(n[:-10]) if n[:-10] in PRIORITY else len(PRIORITY), n),
    )
    if not names:
        raise RuntimeError("no *-json-data repos found in GitLab group %s" % GROUP)
    chosen = names if limit is None else names[:limit]
    files, nbytes = [str(out_dir / "providers.json"), str(out_dir / "repos.json")], 0
    for name in chosen:
        dest = out_dir / (name + ".tar.gz")
        if not dest.exists():
            url = "%s/%s/%s/-/archive/master/%s-master.tar.gz" % (GITLAB, GROUP, name, name)
            http.download(url, dest, max_bytes=SAMPLE_BYTES if limit is not None else None, timeout=900, resume=False)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": files,
        "records": len(chosen),
        "notes": "%d of %d provider archives, %d bytes; %d providers in the API" % (len(chosen), len(names), nbytes, len(providers)),
    }

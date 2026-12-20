"""Fetch taxcalc-policy-parameters: US federal tax law as machine-readable parameters (PSLmodels Tax-Calculator).

policy_current_law.json holds about 240 parameters (rates, brackets, standard deduction, phase-outs, credits, AMT, payroll
caps ...) with a value per year 2013-2035, each with its IRC section citation and indexing rule. The repo also carries
reform files (TCJA, ARPA, CARES, ...), growth factors, and the human-readable parameter guide.

fetch(out_dir, limit=None)
  limit=N    -> the N most useful files (policy_current_law.json first)
  limit=None -> every JSON/CSV/MD file under taxcalc/ and docs/guide, docs/about (about 100 files, about 1.5 MB)
"""

import json
from pathlib import Path

from ofd import http

REPO = "PSLmodels/Tax-Calculator"
TREE = "https://api.github.com/repos/%s/git/trees/master?recursive=1" % REPO
RAW = "https://raw.githubusercontent.com/%s/master/" % REPO
FIRST = ["taxcalc/policy_current_law.json"]


def wanted(path):
    if path in FIRST:
        return True
    if path.startswith("taxcalc/") and path.endswith((".json", ".csv", ".md")) and "/tests/" not in path:
        return True
    return path.startswith(("docs/guide/", "docs/about/")) and path.endswith(".md")


ZIP = "https://codeload.github.com/%s/zip/refs/heads/master" % REPO


def list_paths():
    """Tree API when available (60 calls/hour/IP, often exhausted on shared machines), else the repo zip."""
    try:
        tree = http.get_json(TREE)["tree"]
        return [t["path"] for t in tree if t["type"] == "blob" and wanted(t["path"])], None
    except http.FetchError:
        import io
        import zipfile

        z = zipfile.ZipFile(io.BytesIO(http.get(ZIP, timeout=300).content))
        out = {}
        for n in z.namelist():
            rel = n.split("/", 1)[-1]
            if not n.endswith("/") and wanted(rel):
                out[rel] = z.read(n)
        return list(out), out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    paths, blobs = list_paths()
    paths.sort(key=lambda p: (p not in FIRST, p))
    if limit is not None:
        paths = paths[:limit]
    files = []
    for p in paths:
        dest = out_dir / p
        if not dest.exists():
            if blobs is not None:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(blobs[p])
            else:
                http.download(RAW + p, dest)
        files.append(str(dest))
    n_params = 0
    pcl = out_dir / FIRST[0]
    if pcl.exists():
        n_params = len([k for k in json.loads(pcl.read_text(encoding="utf-8")) if k != "schema"])
    return {
        "files": files[:20],
        "records": n_params,
        "notes": "%d files; policy_current_law.json has %d parameters" % (len(files), n_params),
    }

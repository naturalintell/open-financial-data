"""Fetch aws-open-data-registry-finance: the AWS Open Data Registry (Registry of Open Data on AWS) dataset YAMLs.

One record = one registry entry (awslabs/open-data-registry, ~1,500 YAML files): name, description, tags,
licence, update frequency, managing org, S3 resources (ARN, region, requester-pays flag), tutorials and
publications. The whole registry is read from one codeload.github.com tarball (about 2.5 MB; no GitHub API call, so the
60/hour unauthenticated API limit does not apply). Each record carries `finance_match` (true when the name, tags or description mention finance,
economics, markets, crypto, taxes, loans, trading, the LEI etc.) so a later session can select the relevant buckets.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N YAML files, finance-looking file names first
  limit=None -> every YAML file in the registry (one 2.5 MB download)
"""

import json
import re
import tarfile
from pathlib import Path

from ofd import http

TARBALL = "https://codeload.github.com/awslabs/open-data-registry/tar.gz/refs/heads/main"
NAME_HINT = re.compile(
    r"sec|financ|bank|econ|stock|market|price|crypto|bitcoin|ethereum|census|tax|trade|fred|bls|"
    r"invest|fund|loan|mortgage|fdic|cftc|edgar|commod|energy|patent|company|business|gdp|budget",
    re.I,
)
FINANCE = re.compile(
    r"\b(financ\w*|econom\w*|stock market|stock exchange|stocks?|equit(?:y|ies)|bonds?|securities|"
    r"sec filings|edgar|taxes|taxation|tax records|crypto\w*|blockchain|bitcoin|ethereum|loans?|mortgage\w*|"
    r"insurance|commodit\w+|gdp|inflation|legal entity identifier|lei|form 990|nonprofit|trades?|"
    r"market data|trading|price data|central bank|exchange rates?|procurement|spending)\b",
    re.I,
)


def _scalar(text, key):
    m = re.search(r"^%s:\s*(.+?)\s*$" % key, text, re.M)
    return m.group(1).strip().strip('"') if m else None


def _tags(text):
    m = re.search(r"^Tags:\s*\n((?:\s+-\s.*\n?)+)", text, re.M)
    return [t.strip().lstrip("-").strip() for t in m.group(1).splitlines()] if m else []


def _resources(text):
    out = []
    for arn in re.findall(r"ARN:\s*(\S+)", text):
        out.append(arn)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tgz = out_dir / "_registry.tar.gz"
    http.download(TARBALL, tgz)
    texts = {}
    with tarfile.open(tgz, "r:gz") as tf:
        for m in tf.getmembers():
            rel = m.name.split("/", 1)[-1]
            if m.isfile() and rel.startswith("datasets/") and rel.endswith(".yaml"):
                texts[rel] = tf.extractfile(m).read().decode("utf-8", errors="replace")
    tgz.unlink()
    paths = sorted(texts)
    n_total = len(paths)

    def _is_fin(p):
        t = texts[p]
        return bool(FINANCE.search(" ".join([_scalar(t, "Name") or "", _scalar(t, "Description") or "", " ".join(_tags(t))])))

    # finance-looking entries first so a sample is representative; the full run writes everything
    paths.sort(key=lambda p: (0 if _is_fin(p) else 1, p))
    if limit is not None:
        paths = paths[:limit]
    out = out_dir / "registry.jsonl"
    n = fin = 0
    with open(out, "w", encoding="utf-8") as fh:
        for p in paths:
            text = texts[p]
            name = _scalar(text, "Name")
            desc = _scalar(text, "Description") or ""
            tags = _tags(text)
            match = bool(FINANCE.search(" ".join([name or "", desc, " ".join(tags)])))
            fin += match
            fh.write(
                json.dumps(
                    {
                        "path": p,
                        "slug": p.rsplit("/", 1)[-1][:-5],
                        "name": name,
                        "tags": tags,
                        "deprecated": _scalar(text, "Deprecated") == "True",
                        "update_frequency": _scalar(text, "UpdateFrequency"),
                        "managed_by": _scalar(text, "ManagedBy"),
                        "documentation": _scalar(text, "Documentation"),
                        "arns": _resources(text),
                        "requester_pays": "RequesterPays: True" in text,
                        "finance_match": match,
                        "url": "https://registry.opendata.aws/" + p.rsplit("/", 1)[-1][:-5] + "/",
                        "yaml": text,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            n += 1
    return {
        "files": [str(out)],
        "records": n,
        "notes": "%d of %d fetched entries match the finance filter; registry holds %d YAMLs" % (fin, n, n_total),
    }

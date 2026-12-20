"""Fetch hf-pd-newspapers-europe-nz: Public-domain historical newspaper OCR text: French (Gallica), German (DDB), New Zealand (Papers Past), Spanish (BDH), Europeana (Hugging Face)

Hugging Face dataset repos used (see REPOS):
  data repo    PleIAs/French-PD-Newspapers, storytracer/German-PD-Newspapers, PleIAs/NewZealand-PD-Newspapers, PleIAs/Spanish-PD-Newspapers, biglam/europeana_newspapers
  rows repo(s)   (datasets-server /rows, used for the readable sample)
Per repo the fetcher saves:
  card.json    Hub repo metadata (licence tag, tags, downloads)
  size.json    datasets-server /size (rows, parquet bytes, in-memory bytes)
  files.json   the repo file tree (path, size) from /api/datasets/<id>/tree/main?recursive=true
  rows.jsonl   real records from datasets-server /rows (only for the rows repos; text trimmed to 6,000 characters)
  <shard>.head the first 2 MB of one raw parquet data file of the data repo (sample mode), proof the file tree is downloadable
  <shard>.head.literals.txt  long printable runs found in that head (snappy keeps literal text uncompressed): real page text
Full run (limit=None) additionally downloads every data file of the data repo (parquet and json files), resumable.

fetch(out_dir, limit=None)
  limit=N    -> N rows per rows repo (pages of <=100) at spread-out offsets, plus the file tree and one 2 MB shard head
  limit=None -> metadata, a 100-row sample and every data file of the data repo (about 450 GB of text parquet over five repos, ALTO XML skipped)
Parquet needs pyarrow or duckdb to read; the harness only counts the .jsonl rows.
"""

import json
from pathlib import Path

from ofd import http

HUB = "https://huggingface.co/api/datasets/"
DS = "https://datasets-server.huggingface.co/"
RESOLVE = "https://huggingface.co/datasets/"
DATA_REPOS = [
    "PleIAs/French-PD-Newspapers",
    "storytracer/German-PD-Newspapers",
    "PleIAs/NewZealand-PD-Newspapers",
    "PleIAs/Spanish-PD-Newspapers",
    "biglam/europeana_newspapers",
]
ROWS_REPOS = []
CONFIGS = {}  # optional {repo: [config,...]}; empty = all configs reported by /splits
DATA_EXT = (".parquet", ".jsonl", ".json", ".csv", ".jsonl.gz", ".json.gz", ".zip", ".tar")
HEAD_BYTES = 2_000_000


def _safe(repo):
    return repo.replace("/", "__")


def _try_json(url, params=None):
    try:
        return http.request(url, params=params, retries=2, timeout=60).json()
    except Exception as e:  # one broken endpoint (for example a 429 from datasets-server) must not hide the rest
        return {"error": str(e)[:300]}


def _literal_runs(path, min_chars=300):
    """Best effort preview of a snappy-compressed parquet slice: snappy stores literal runs uncompressed, so long
    printable runs in the raw bytes are real text. Written next to the head file as .literals.txt (not a parser)."""
    import re

    raw = Path(path).read_bytes().decode("utf-8", errors="ignore")
    runs = re.findall(r"[^\x00-\x08\x0b-\x1f\x7f\ufffd]{%d,}" % min_chars, raw)
    Path(str(path) + ".literals.txt").write_text("\n\n----\n\n".join(runs[:40]), encoding="utf-8")
    return len(runs)


def _tree(repo):
    """Full recursive file listing; the Hub API pages at 1,000 entries and links the next page in a Link header."""
    import re

    out, url, params = [], HUB + repo + "/tree/main", {"recursive": "true"}
    while url:
        try:
            r = http.request(url, params=params, retries=2, timeout=60)
            page = r.json()
        except Exception:
            break
        if not isinstance(page, list):
            break
        out += page
        m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("link", "") or r.headers.get("Link", "") or "")
        url, params = (m.group(1) if m else None), None
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for repo in sorted(set(DATA_REPOS) | set(ROWS_REPOS)):
        d = out_dir / _safe(repo)
        d.mkdir(exist_ok=True)
        for name, obj in (("card.json", _try_json(HUB + repo)), ("size.json", _try_json(DS + "size", {"dataset": repo}))):
            (d / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
            files.append(str(d / name))
        tree = _tree(repo)
        (d / "files.json").write_text(
            json.dumps([{"path": t.get("path"), "size": t.get("size")} for t in tree if t.get("type") == "file"]), encoding="utf-8"
        )
        files.append(str(d / "files.json"))
        data = [t for t in tree if t.get("type") == "file" and t["path"].endswith(DATA_EXT)]
        if repo in DATA_REPOS and data:
            if limit is None:
                for t in [x for x in data if not x["path"].startswith("alto/")]:  # skip raw ALTO XML (biglam/europeana_newspapers)
                    dest = d / t["path"].replace("/", "__")
                    if not dest.exists():
                        http.download(RESOLVE + repo + "/resolve/main/" + t["path"], dest, timeout=1800)
                    files.append(str(dest))
            else:
                pref = [x for x in data if not x["path"].startswith("alto/")] or data
                t = pref[len(pref) // 2]
                dest = d / (t["path"].replace("/", "__") + ".head")
                if not dest.exists():
                    http.download(RESOLVE + repo + "/resolve/main/" + t["path"], dest, max_bytes=HEAD_BYTES, timeout=300)
                files.append(str(dest))
                if _literal_runs(dest):
                    files.append(str(dest) + ".literals.txt")
                    records += 1
        if repo in ROWS_REPOS:
            splits = _try_json(DS + "splits", {"dataset": repo}).get("splits") or []
            want_cfg = CONFIGS.get(repo)
            seen, n = set(), (limit if limit is not None else 100)
            got = 0
            with open(d / "rows.jsonl", "w", encoding="utf-8") as fh:
                for sp in splits:
                    key = (sp["config"], sp["split"])
                    if key in seen or (want_cfg and sp["config"] not in want_cfg):
                        continue
                    seen.add(key)
                    sizes = _try_json(DS + "size", {"dataset": repo, "config": sp["config"]})
                    total = (((sizes.get("size") or {}).get("config") or {}).get("num_rows")) or 0
                    per = max(1, n // 4)
                    for k in range(4):
                        offset = int(total * k / 4) if total else 0
                        page = _try_json(
                            DS + "rows",
                            {"dataset": repo, "config": sp["config"], "split": sp["split"], "offset": offset, "length": min(100, per)},
                        )
                        rows = page.get("rows") or []
                        if not rows and page.get("error"):
                            notes.append("%s %s: %s" % (repo, sp["config"], page["error"][:100]))
                        for r in rows:
                            row = r.get("row", r)
                            for kk, vv in list(row.items()):
                                if isinstance(vv, str) and len(vv) > 6000:
                                    row[kk] = vv[:6000]
                            row["_config"] = sp["config"]
                            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                            got += 1
                    if got >= n:
                        break
            files.append(str(d / "rows.jsonl"))
            records += got
    return {"files": files, "records": records, "notes": "; ".join(notes) or "ok"}

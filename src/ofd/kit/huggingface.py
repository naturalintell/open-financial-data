"""Building blocks for fetchers of datasets hosted on the Hugging Face Hub.

    from ofd.kit import huggingface

Three places serve a dataset repo, all keyless:

* the Hub API (``https://huggingface.co/api/datasets/<repo>``): repo card and file tree;
* the file CDN (``https://huggingface.co/datasets/<repo>/resolve/main/<path>``): the raw files;
* the dataset viewer (``https://datasets-server.huggingface.co``): row counts and rows
  (``/size``, ``/splits``, ``/rows``, ``/first-rows``) for repos whose files are Parquet.

The first half of this module is pure (URL building, Link-header paging, CSV rendering,
offsets, text caps) and is unit-tested without a network. The second half talks to the Hub
through ``ofd.http``; nothing runs at import time.

Whole-fetcher drivers for the two common shapes of source:

* ``fetch_repos``: repo cards, viewer sample rows and, in a full run, every data file;
* ``fetch_shards``: a manifest of Parquet shards, sample rows from ``/first-rows``, and in a full
  run the shards themselves.
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .. import http

HUB = "https://huggingface.co"
API = HUB + "/api/datasets/"
SERVER = "https://datasets-server.huggingface.co"
DATA_EXT = (".parquet", ".jsonl", ".json", ".csv", ".tsv", ".txt", ".gz", ".zip", ".arrow")

_NEXT_LINK = re.compile(r'<([^>]+)>;\s*rel="next"')


# ---------------------------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------------------------


def safe_name(repo: str) -> str:
    """A repo id as a directory name: ``org/name`` becomes ``org__name``."""
    return repo.replace("/", "__")


def tree_url(repo: str, path: Optional[str] = None) -> str:
    """Hub API URL listing the files of ``repo`` on the main branch; with ``path`` it lists that folder (``path=""`` is the root)."""
    if path is None:
        return "%s%s/tree/main" % (API, repo)
    return "%s%s/tree/main/%s" % (API, repo, path)


def resolve_url(repo: str, path: str) -> str:
    """CDN URL of one file of a dataset repo on the main branch."""
    return "%s/datasets/%s/resolve/main/%s" % (HUB, repo, path)


def next_link(link_header: Optional[str]) -> Optional[str]:
    """The ``rel="next"`` URL of an HTTP ``Link`` header, or None on the last page."""
    m = _NEXT_LINK.search(link_header or "")
    return m.group(1) if m else None


def only_files(entries: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The entries of a tree listing that are files (the Hub also lists directories)."""
    return [e for e in entries if e.get("type") == "file"]


def shard_entries(entries: Iterable[Dict[str, Any]], repo: str, pattern: re.Pattern[str]) -> List[Dict[str, Any]]:
    """Manifest rows ``{dataset, path, bytes, url}`` for the files of a listing whose path matches ``pattern``."""
    return [
        {"dataset": repo, "path": e["path"], "bytes": e.get("size"), "url": resolve_url(repo, e["path"])}
        for e in entries
        if e.get("type") == "file" and pattern.search(e["path"])
    ]


def evenly_spaced_offsets(total: int, pages: int, length: int = 100) -> List[int]:
    """``pages`` row offsets spread evenly over ``total`` rows, each leaving room for ``length`` rows."""
    step = max(length, total // pages)
    return [min(i * step, max(0, total - length)) for i in range(pages)]


def cap_text_fields(row: Dict[str, Any], cap: int) -> Dict[str, Any]:
    """Truncate every string value of ``row`` longer than ``cap`` characters, in place; returns the row."""
    for k, v in list(row.items()):
        if isinstance(v, str) and len(v) > cap:
            row[k] = v[:cap]
    return row


def cut_at_last_newline(data: bytes) -> bytes:
    """``data`` up to and including its last newline (a truncated JSON-lines prefix keeps whole lines only)."""
    return data[: data.rfind(b"\n") + 1]


def rows_csv_text(cols: Sequence[str], rows: Sequence[Dict[str, Any]], ndigits: Optional[int] = None) -> str:
    """Render viewer rows as CSV: ``None`` becomes an empty cell; floats are rounded to ``ndigits`` when it is given."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for row in rows:
        if ndigits is None:
            w.writerow(["" if row[c] is None else row[c] for c in cols])
        else:
            w.writerow([round(row[c], ndigits) if isinstance(row[c], float) else ("" if row[c] is None else row[c]) for c in cols])
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------
# Hub API, file CDN and dataset viewer
# ---------------------------------------------------------------------------------------------


def try_json(url: str, params: Optional[Dict[str, Any]] = None) -> Any:
    """GET JSON, or ``{"error": "<message>"}`` when the request fails: one broken endpoint must not hide the rest."""
    try:
        return http.get_json(url, params=params)
    except Exception as e:
        return {"error": str(e)[:300]}


def list_paged(url: str, params: Optional[Dict[str, Any]] = None, max_pages: Optional[int] = None) -> List[Dict[str, Any]]:
    """Every JSON entry of a Hub listing, following the ``Link: rel="next"`` paging (at most ``max_pages`` pages)."""
    out: List[Dict[str, Any]] = []
    pages = 0
    next_url: Optional[str] = url
    while next_url:
        r = http.get(next_url, params=params)
        out.extend(r.json())
        next_url, params = next_link(r.headers.get("link", "")), None
        pages += 1
        if max_pages and pages >= max_pages:
            break
    return out


def list_files(repo: str, path: str = "", recursive: bool = True) -> List[Dict[str, Any]]:
    """All files of a dataset repo under ``path`` (entries carry ``path`` and ``size``)."""
    params = {"recursive": "true" if recursive else "false", "expand": "false"}
    return only_files(list_paged(tree_url(repo, path), params))


def list_shards(repo: str, pattern: re.Pattern[str]) -> List[Dict[str, Any]]:
    """Manifest of the files of ``repo`` whose path matches ``pattern`` (see ``shard_entries``)."""
    return shard_entries(list_paged(tree_url(repo), {"recursive": "true"}), repo, pattern)


def download_file(repo: str, path: str, dest: Any, max_bytes: Optional[int] = None, timeout: Optional[float] = None) -> str:
    """Download one repo file to ``dest`` unless it already exists (resumable runs); returns the path as a string."""
    dest = Path(dest)
    if not dest.exists():
        kw: Dict[str, Any] = {}
        if max_bytes is not None:
            kw["max_bytes"] = max_bytes
        if timeout is not None:
            kw["timeout"] = timeout
        http.download(resolve_url(repo, path), dest, **kw)
    return str(dest)


def jsonl_head(repo: str, path: str, dest: Any, nbytes: int) -> str:
    """Save the first ``nbytes`` of a remote JSON-lines file, cut at the last complete line."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(cut_at_last_newline(http.get(resolve_url(repo, path), max_bytes=nbytes).content))
    return str(dest)


def total_rows(repo: str) -> int:
    """Row count of the whole dataset from the viewer's ``/size``."""
    r = http.get_json(SERVER + "/size", params={"dataset": repo})
    return int(r["size"]["dataset"]["num_rows"])


def read_rows(
    repo: str, config: str, split: str, offsets: Iterable[int], length: int = 100
) -> Tuple[Optional[List[str]], List[Dict[str, Any]]]:
    """Pages of ``length`` rows at each offset through ``/rows``: ``(column names, rows)``."""
    cols: Optional[List[str]] = None
    rows: List[Dict[str, Any]] = []
    for off in offsets:
        r = http.get_json(SERVER + "/rows", params={"dataset": repo, "config": config, "split": split, "offset": off, "length": length})
        cols = cols or [f["name"] for f in r["features"]]
        rows.extend(x["row"] for x in r["rows"])
    return cols, rows


def rows_to_csv(
    repo: str, config: str, split: str, dest: Any, offsets: Iterable[int], length: int = 100, ndigits: Optional[int] = None
) -> int:
    """Sample rows through ``/rows`` and write them as CSV (the rows a Parquet reader would give); returns the row count."""
    cols, rows = read_rows(repo, config, split, offsets, length)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(rows_csv_text(cols or [], rows, ndigits), encoding="utf-8")
    return len(rows)


def sample_first_rows(repo: str, n: int, dest: Any, text_cap: Optional[int] = None, config: str = "default", split: str = "train") -> int:
    """Write the first rows (at most 100) of a dataset as JSON lines through the cached ``/first-rows`` endpoint."""
    d = http.get_json(SERVER + "/first-rows", params={"dataset": repo, "config": config, "split": split}, timeout=120, retries=6)
    got = 0
    with open(dest, "w", encoding="utf-8") as fh:
        for r in d.get("rows", [])[:n]:
            row = r["row"]
            if text_cap:
                cap_text_fields(row, text_cap)
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            got += 1
    return got


# ---------------------------------------------------------------------------------------------
# Whole-fetcher drivers
# ---------------------------------------------------------------------------------------------


def fetch_repos(
    out_dir: Any,
    repos: Sequence[str],
    limit: Optional[int] = None,
    max_pages_full_sample: int = 1,
    data_ext: Tuple[str, ...] = DATA_EXT,
) -> Dict[str, Any]:
    """Fetch one or more dataset repos. Per repo, under ``out_dir/<org>__<name>/``:

    * ``card.json``: Hub repo metadata; ``size.json``: viewer ``/size``; ``files.json``: the file tree;
    * ``rows.jsonl``: sample rows from ``/rows`` per config and split, tagged ``_config`` and ``_split``.

    ``limit`` is the number of sample rows per repo (pages of at most 100); with ``limit=None`` one page per
    config and split is sampled and every data file of the repo is downloaded too (existing files are skipped).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: List[str] = []
    records = 0
    notes: List[str] = []
    n = limit if limit is not None else 100
    for repo in repos:
        d = out_dir / safe_name(repo)
        d.mkdir(exist_ok=True)
        card = try_json(API + repo)
        (d / "card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
        size = try_json(SERVER + "/size", {"dataset": repo})
        (d / "size.json").write_text(json.dumps(size, ensure_ascii=False), encoding="utf-8")
        files += [str(d / "card.json"), str(d / "size.json")]
        splits = try_json(SERVER + "/splits", {"dataset": repo}).get("splits") or []
        rows_path = d / "rows.jsonl"
        got = 0
        with open(rows_path, "w", encoding="utf-8") as fh:
            seen = set()
            for sp in splits:
                key = (sp["config"], sp["split"])
                if key in seen:
                    continue
                seen.add(key)
                want = n
                offset = 0
                while want > 0:
                    page = try_json(
                        SERVER + "/rows",
                        {"dataset": repo, "config": sp["config"], "split": sp["split"], "offset": offset, "length": min(100, want)},
                    )
                    rows = page.get("rows") or []
                    if not rows:
                        if page.get("error"):
                            notes.append("%s %s/%s: %s" % (repo, sp["config"], sp["split"], page["error"][:120]))
                        break
                    for r in rows:
                        row = r.get("row", r)
                        row["_config"], row["_split"] = sp["config"], sp["split"]
                        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                        got += 1
                    offset += len(rows)
                    want -= len(rows)
                    if limit is None and offset // 100 >= max_pages_full_sample:
                        break
                if limit is not None and got >= n:
                    break
        files.append(str(rows_path))
        records += got
        tree = try_json(tree_url(repo), {"recursive": "true"})
        (d / "files.json").write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")
        files.append(str(d / "files.json"))
        if limit is None and isinstance(tree, list):
            for f in tree:
                p = f.get("path", "")
                if f.get("type") != "file" or not p.lower().endswith(data_ext):
                    continue
                dest = d / "raw" / p
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists() and dest.stat().st_size > 0:
                    continue
                http.download(resolve_url(repo, p), dest)
                files.append(str(dest))
    return {"files": files, "records": records, "notes": "; ".join(notes) or "ok"}


def fetch_shards(
    out_dir: Any, repos: Sequence[str], pattern: re.Pattern[str], text_cap: int, limit: Optional[int] = None
) -> Dict[str, Any]:
    """Fetch Parquet-shard datasets (OCR text and the like).

    Writes ``files.jsonl``, the manifest of every shard of every repo (path, size, URL). In sample mode it adds
    ``rows_<i>.jsonl`` with the first ``limit`` rows (at most 100) of each repo from ``/first-rows``, text fields
    capped at ``text_cap`` characters. A full run downloads every shard under ``data/<org>__<name>/`` (resumable).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest: List[Dict[str, Any]] = []
    for repo in repos:
        manifest += list_shards(repo, pattern)
    with open(out_dir / "files.jsonl", "w", encoding="utf-8") as fh:
        for m in manifest:
            fh.write(json.dumps(m) + "\n")
    files = [str(out_dir / "files.jsonl")]
    records = 0
    if limit is not None:
        for i, repo in enumerate(repos):
            dest = out_dir / ("rows_%d.jsonl" % i)
            records += sample_first_rows(repo, limit, dest, text_cap)
            files.append(str(dest))
        return {
            "files": files,
            "records": records,
            "notes": "%d shards, %.1f GB listed; %d sample rows" % (len(manifest), sum(m["bytes"] or 0 for m in manifest) / 1e9, records),
        }
    for m in manifest:
        dest = out_dir / "data" / safe_name(m["dataset"]) / m["path"]
        if dest.exists() and m["bytes"] and dest.stat().st_size == m["bytes"]:
            files.append(str(dest))
            continue
        http.download(m["url"], str(dest), timeout=600)
        files.append(str(dest))
    return {"files": files, "records": len(manifest), "notes": "downloaded %d shards" % len(manifest)}

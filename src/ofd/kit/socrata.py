"""Socrata (SODA) open-data portals: row counts, offset and keyset paging, page download with resume.

    from ofd.kit import socrata

    socrata.fetch_jsonl_offset(out_dir, datasets, limit)   # JSONL page files, $order=:id with $limit/$offset
    socrata.fetch_jsonl_mixed(out_dir, host, datasets, limit)   # keyset paging for big tables, offset for small ones
    socrata.fetch_csv_pages(out_dir, datasets, limit)      # CSV page files sized from a row count
    socrata.fetch_csv_chunks(out_dir, datasets, limit)     # one sample CSV, or page files per dataset directory
    socrata.fetch_jsonl_files(out_dir, datasets, limit)    # one JSONL file per dataset with a .done marker

Dataset mappings are ``name -> (host, resource id)`` unless stated otherwise. ``limit=N`` is sample mode (first N
rows of every dataset), ``limit=None`` is the full, resumable run: finished page files are skipped. The optional
``SOCRATA_APP_TOKEN`` in ``.env`` lifts Socrata's throttling and is never required.

The pure helpers (URLs, paging arithmetic, keyset cursors, row counting) do no I/O beyond local files; the
``fetch_*`` and ``count_rows`` functions talk to the portal through ``ofd.http``.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .. import config, http

PAGE = 50000
ORDER = ":id"

# ---------------------------------------------------------------- pure helpers


def resource_url(host: str, rid: str, ext: str = "json") -> str:
    """The SODA endpoint of one dataset: ``https://<host>/resource/<rid>.<ext>`` (``json`` or ``csv``)."""
    return "https://%s/resource/%s.%s" % (host, rid, ext)


def app_headers() -> Optional[Dict[str, str]]:
    """``X-App-Token`` header from ``SOCRATA_APP_TOKEN`` in ``.env``, or None when it is not set."""
    token = config.get("SOCRATA_APP_TOKEN")
    return {"X-App-Token": token} if token else None


def next_size(page: int, want: Optional[int], offset: int) -> int:
    """Rows to request next: a full ``page``, or what remains of ``want`` (None = no cap). Zero or less means stop."""
    return page if want is None else min(page, want - offset)


def offset_params(offset: int, size: int, order: str = ORDER) -> Dict[str, Any]:
    """SODA query for one offset page, ordered so paging is stable."""
    return {"$order": order, "$limit": size, "$offset": offset}


def quote(value: Any) -> str:
    """A SoQL string literal: single quotes doubled."""
    return "'" + str(value).replace("'", "''") + "'"


def keyset_params(key: str, size: int, last: Any = None) -> Dict[str, Any]:
    """SODA query for one keyset page: rows with ``key`` greater than ``last`` (the first page when None)."""
    params: Dict[str, Any] = {"$order": key, "$limit": size}
    if last is not None:
        params["$where"] = "%s > %s" % (key, quote(last))
    return params


def trim_key_group(rows: List[dict], key: str) -> List[dict]:
    """Drop the trailing run of rows that share the last row's ``key``, so a key never straddles two pages.

    Raises ``http.FetchError`` when the whole page is one key value (the cursor could never advance).
    """
    last = rows[-1].get(key)
    i = len(rows)
    while i > 0 and rows[i - 1].get(key) == last:
        i -= 1
    if i == 0:
        raise http.FetchError("a single %s value fills a whole page" % key, None, None)
    return rows[:i]


def jsonl_text(rows: Iterable[dict]) -> str:
    """Rows as JSON lines (UTF-8 text, one object per line)."""
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def count_lines(path: Any) -> int:
    """Number of lines in a file."""
    with open(path, "rb") as fh:
        return sum(1 for _ in fh)


def csv_data_rows(text: str) -> int:
    """Data rows of a CSV page: records minus the header line (quoted newlines are handled)."""
    return max(0, sum(1 for _ in csv.reader(io.StringIO(text))) - 1)


def csv_file_data_rows(path: Any) -> int:
    """``csv_data_rows`` for a UTF-8 file on disk."""
    with open(path, encoding="utf-8") as fh:
        return max(0, sum(1 for _ in csv.reader(fh)) - 1)


def write_atomic(dest: Path, text: str) -> None:
    """Write ``text`` to ``dest`` through a ``.part`` file, so a finished page file is never partial."""
    tmp = dest.with_suffix(".part")
    tmp.write_text(text, encoding="utf-8")
    tmp.rename(dest)


def count_rows(host: str, rid: str, timeout: float = 60) -> int:
    """Row count of a dataset (``$select=count(*)``)."""
    rows = http.get_json(resource_url(host, rid), params={"$select": "count(*)"}, timeout=timeout)
    return int(rows[0]["count"])


# ---------------------------------------------------------------- JSONL pages


def fetch_jsonl_pages(
    out_dir: Path, name: str, url: str, limit: Optional[int], page: int = PAGE, timeout: float = 240, headers: Optional[dict] = None
) -> Tuple[List[str], int]:
    """One dataset as JSONL page files ``<name>__<offset>.jsonl`` using offset paging. Returns (files, rows).

    Existing page files are counted, not re-downloaded. Paging stops on a short or empty page.
    """
    files: List[str] = []
    total = offset = 0
    while True:
        size = next_size(page, limit, offset)
        if size <= 0:
            break
        dest = out_dir / ("%s__%09d.jsonl" % (name, offset))
        if dest.exists():
            n = count_lines(dest)
        else:
            rows = http.get_json(url, params=offset_params(offset, size), headers=headers, timeout=timeout, retries=4)
            n = len(rows)
            if n:
                write_atomic(dest, jsonl_text(rows))
        if n:
            files.append(str(dest))
            total += n
        offset += n
        if n < size:
            break
    return files, total


def fetch_jsonl_keyset(
    out_dir: Path,
    name: str,
    url: str,
    key: str,
    limit: Optional[int],
    page: int = PAGE,
    timeout: float = 240,
    headers: Optional[dict] = None,
) -> Tuple[List[str], int]:
    """One big dataset as JSONL page files ``<name>__p<n>.jsonl`` using keyset paging on ``key``.

    Offset paging times out beyond a few million rows; ``key > last ORDER BY key`` stays fast at any depth. A full
    page is cut back to the last complete key group. Resumable: the last key is read from the last page file, and
    ``<name>.done`` marks a finished table.
    """
    done = out_dir / (name + ".done")
    existing = sorted(out_dir.glob(name + "__p*.jsonl"))
    files = [str(p) for p in existing]
    total = sum(count_lines(p) for p in existing)
    if done.exists():
        return files, total
    last = None
    if existing:
        with open(existing[-1], "rb") as fh:
            last = json.loads(fh.read().splitlines()[-1])[key]
    n_page = len(existing)
    while True:
        size = page if limit is None else min(page, limit)
        rows = http.get_json(url, params=keyset_params(key, size, last), headers=headers, timeout=timeout, retries=4)
        full = len(rows) >= size
        if full and limit is None:  # drop the trailing, possibly incomplete key group
            try:
                rows = trim_key_group(rows, key)
            except http.FetchError as e:
                raise http.FetchError(str(e), None, url) from None
        if rows:
            dest = out_dir / ("%s__p%07d.jsonl" % (name, n_page))
            write_atomic(dest, jsonl_text(rows))
            files.append(str(dest))
            total += len(rows)
            n_page += 1
        if not full or limit is not None:
            if limit is None:
                done.write_text("")
            break
        last = rows[-1][key]
    return files, total


def fetch_jsonl_offset(
    out_dir: Any, datasets: Dict[str, Tuple[str, str]], limit: Optional[int] = None, page: int = PAGE, timeout: float = 240
) -> Dict[str, Any]:
    """Every dataset (``name -> (host, resource id)``) as offset-paged JSONL files. Returns the fetch result dict."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    headers = app_headers()
    files: List[str] = []
    total = 0
    for name, (host, rid) in datasets.items():
        f, n = fetch_jsonl_pages(out_dir, name, resource_url(host, rid), limit, page, timeout, headers)
        files += f
        total += n
    return {"files": files, "records": total, "notes": "%d datasets" % len(datasets)}


def fetch_jsonl_mixed(
    out_dir: Any,
    host: str,
    datasets: Dict[str, Tuple[str, Optional[str]]],
    limit: Optional[int] = None,
    page: int = PAGE,
    offset_timeout: float = 180,
    keyset_timeout: float = 240,
) -> Dict[str, Any]:
    """Datasets of one portal as ``name -> (resource id, keyset column or None)``.

    A keyset column selects keyset paging (big tables); None selects offset paging (small tables).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    headers = app_headers()
    files: List[str] = []
    total = 0
    for name, (rid, key) in datasets.items():
        url = resource_url(host, rid)
        if key:
            f, n = fetch_jsonl_keyset(out_dir, name, url, key, limit, page, keyset_timeout, headers)
        else:
            f, n = fetch_jsonl_pages(out_dir, name, url, limit, page, offset_timeout, headers)
        files += f
        total += n
    return {"files": files, "records": total, "notes": "%d datasets" % len(datasets)}


# ---------------------------------------------------------------- CSV pages


def fetch_csv_pages(
    out_dir: Any,
    datasets: Dict[str, Tuple[str, str]],
    limit: Optional[int] = None,
    page: int = PAGE,
    count_timeout: float = 60,
    page_timeout: float = 240,
) -> Dict[str, Any]:
    """Every dataset as CSV page files ``<name>-<offset>.csv`` (header once per page), sized from the row count.

    Sample mode re-requests its single page every time; the full run skips page files that exist.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: List[str] = []
    records = 0
    notes: List[str] = []
    for name, (host, rid) in datasets.items():
        base = resource_url(host, rid, "csv")
        total = count_rows(host, rid, count_timeout)
        notes.append("%s: %d rows in the API" % (name, total))
        want = total if limit is None else min(limit, total)
        offset = 0
        while offset < want:
            size = min(page, want - offset)
            dest = out_dir / ("%s-%08d.csv" % (name, offset))
            if limit is not None or not dest.exists():
                text = http.get_text(base, params={"$limit": size, "$offset": offset, "$order": ORDER}, timeout=page_timeout)
                dest.write_text(text, encoding="utf-8")
                n = csv_data_rows(text)
            else:
                n = csv_file_data_rows(dest)
            files.append(str(dest))
            records += n
            if n == 0:
                break
            offset += n
    return {"files": files, "records": records, "notes": "; ".join(notes)}


def fetch_csv_chunks(out_dir: Any, datasets: List[Tuple[str, str, str]], limit: Optional[int] = None, page: int = PAGE) -> Dict[str, Any]:
    """Datasets as ``(name, host, resource id)``, one directory each.

    Sample mode writes ``<name>/sample.csv``; the full run writes ``<name>/page-<offset>.csv`` files (existing
    ones skipped) and counts rows from the API. Only the first 30 files are listed in the result.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: List[str] = []
    rows = 0
    notes: List[str] = []
    for name, host, rid in datasets:
        url = resource_url(host, rid, "csv")
        ddir = out_dir / name
        ddir.mkdir(exist_ok=True)
        if limit is not None:
            dest = ddir / "sample.csv"
            data = http.get(url, params={"$limit": limit, "$order": ORDER}, timeout=180).content
            dest.write_bytes(data)
            files.append(str(dest))
            rows += max(data.count(b"\n") - 1, 0)
            notes.append("%s sample ok" % name)
            continue
        total = count_rows(host, rid, 180)
        notes.append("%s=%d" % (name, total))
        for off in range(0, total, page):
            dest = ddir / ("page-%09d.csv" % off)
            if not dest.exists():
                data = http.get(url, params={"$limit": page, "$offset": off, "$order": ORDER}, timeout=300).content
                dest.with_suffix(".part").write_bytes(data)
                dest.with_suffix(".part").replace(dest)
            files.append(str(dest))
        rows += total
    return {"files": files[:30], "records": rows, "notes": "; ".join(notes)}


# ---------------------------------------------------------------- one JSONL file per dataset


def fetch_jsonl_files(
    out_dir: Any, datasets: Dict[str, Tuple[str, str]], limit: Optional[int] = None, page: int = PAGE, timeout: float = 180
) -> Dict[str, Any]:
    """Every dataset as one ``<name>.jsonl`` file, offset-paged. A ``<name>.done`` marker skips it on a full re-run."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: List[str] = []
    total = 0
    for name, (host, rid) in datasets.items():
        url = resource_url(host, rid)
        path = out_dir / (name + ".jsonl")
        done = out_dir / (name + ".done")
        if limit is None and done.exists():
            files.append(str(path))
            continue
        n = offset = 0
        with open(path, "w", encoding="utf-8") as fh:
            while True:
                size = page if limit is None else min(limit - n, page)
                rows = http.get_json(url, params={"$limit": size, "$offset": offset, "$order": ORDER}, timeout=timeout)
                fh.write(jsonl_text(rows))
                n += len(rows)
                offset += len(rows)
                if len(rows) < size or (limit is not None and n >= limit):
                    break
        if limit is None:
            done.write_text("ok")
        files.append(str(path))
        total += n
    return {"files": files, "records": total, "notes": "%d datasets, %d rows" % (len(datasets), total)}

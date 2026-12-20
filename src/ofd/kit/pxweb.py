"""PxWeb statistical databases (Statistics Estonia, Sweden, Norway, Finland and other PX-Web installations).

    from ofd.kit import pxweb

    pxweb.prefer_ipv4()                        # for hosts whose IPv6 address does not answer from every network
    db = pxweb.PxWeb(base, sleep=1.0, prefer=re.compile("econom|financ"))
    db.fetch(out_dir, limit)                   # catalogue + one CSV per table, the whole fetch contract

Every statistical table is a node of a subject tree. ``PxWeb.walk`` lists the tables, ``PxWeb.get_table`` reads one as
CSV (all values of every variable, split by time period when the API refuses the size) and ``PxWeb.fetch`` saves:

  structure/tables.jsonl   one line per table: path, title, variable codes, cell count
  data/<path>.csv          one CSV per table (path separators become ``__``)
  data/_failed.txt         tables that could not be fetched

Query building, time-variable detection and chunk merging are pure functions. All network access goes through
``getter(url) -> parsed JSON`` and ``poster(url, body) -> bytes``, which default to ``ofd.http`` and can be replaced
(tests inject canned responses); ``pause`` is called before every request and defaults to sleeping ``sleep`` seconds.
"""

from __future__ import annotations

import json
import socket
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Pattern, Tuple

from .. import http

TIME_CODES = ("tid", "time", "tlist", "year", "aasta", "vuosi", "ar")
SPLIT_STATUS = (400, 403, 413, 429)  # statuses that mean "too many cells": retry the table in time slices
SAMPLE_CELL_CAP = 60000
_ipv4_installed = False


def prefer_ipv4() -> None:
    """Make name resolution prefer IPv4 for this process (once). Some publishers' AAAA records do not answer everywhere."""
    global _ipv4_installed
    if _ipv4_installed:
        return
    original = socket.getaddrinfo

    def getaddrinfo(*a: Any, **k: Any) -> Any:
        res = original(*a, **k)
        return [r for r in res if r[0] == socket.AF_INET] or res

    socket.getaddrinfo = getaddrinfo  # type: ignore[assignment]
    _ipv4_installed = True


def quote_path(base: str, path: str) -> str:
    """The URL of a node: ``base`` plus the percent-quoted ``path`` (slashes kept)."""
    return base + urllib.parse.quote(path, safe="/")


def is_time_variable(var: Dict[str, Any]) -> bool:
    """True for the time dimension of a table: flagged ``time`` in the metadata or named like one."""
    return bool(var.get("time") or var["code"].lower() in TIME_CODES)


def time_variable(meta: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The first time variable of a table's metadata, or None."""
    for v in meta["variables"]:
        if is_time_variable(v):
            return v
    return None


def cell_count(meta: Dict[str, Any]) -> int:
    """Number of cells in the full table: the product of every variable's value count (at least 1 each)."""
    cells = 1
    for v in meta["variables"]:
        cells *= max(1, len(v["values"]))
    return cells


def build_query(meta: Dict[str, Any], time_values: Optional[List[str]] = None, top: Optional[int] = None) -> Dict[str, Any]:
    """The PxWeb POST body for a CSV query: every value of every variable, with the time variable optionally restricted.

    ``top=N`` keeps the latest N periods; ``time_values`` keeps exactly those periods; neither keeps all.
    """
    q = []
    for v in meta["variables"]:
        if is_time_variable(v) and top:
            q.append({"code": v["code"], "selection": {"filter": "top", "values": [str(top)]}})
        elif is_time_variable(v) and time_values is not None:
            q.append({"code": v["code"], "selection": {"filter": "item", "values": time_values}})
        else:
            q.append({"code": v["code"], "selection": {"filter": "all", "values": ["*"]}})
    return {"query": q, "response": {"format": "csv"}}


def split_nodes(nodes: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Split a listing into (tables, subject folders) by node type ``t`` and ``l``."""
    return [n for n in nodes if n.get("type") == "t"], [n for n in nodes if n.get("type") == "l"]


def preferred_first(nodes: List[Dict[str, Any]], prefer: Pattern[str]) -> List[Dict[str, Any]]:
    """Folders whose id or text match ``prefer`` first (stable), used so sample mode reaches economy subjects early."""
    return sorted(nodes, key=lambda n: 0 if prefer.search(n.get("text", "") + " " + n.get("id", "")) else 1)


def merge_csv_chunks(chunks: List[bytes]) -> List[bytes]:
    """Chunks of one table as CSV bytes: keep the first header, drop the repeated header line of the others."""
    return [chunks[0]] + [c.split(b"\n", 1)[1] if b"\n" in c else b"" for c in chunks[1:]]


def table_file(path: str) -> str:
    """The data file name of a table path: separators become ``__``."""
    return path.strip("/").replace("/", "__") + ".csv"


class PxWeb:
    """One PxWeb installation: ``base`` is the API root, ``sleep`` the pause the publisher's rate limit calls for."""

    def __init__(
        self,
        base: str,
        sleep: float,
        prefer: Pattern[str],
        sample_periods: int = 3,
        getter: Optional[Callable[[str], Any]] = None,
        poster: Optional[Callable[[str, Any], bytes]] = None,
        pause: Optional[Callable[[], None]] = None,
    ) -> None:
        self.base = base
        self.sleep = sleep
        self.prefer = prefer
        self.sample_periods = sample_periods
        self._get = getter or (lambda url: http.get_json(url, timeout=90))
        self._post = poster or (lambda url, body: http.request(url, json_body=body, method="POST", timeout=300).content)
        self._pause = pause or (lambda: time.sleep(self.sleep))

    def url(self, path: str) -> str:
        return quote_path(self.base, path)

    def list_nodes(self, path: str) -> List[Dict[str, Any]]:
        """The children of a node. A few nodes are listed but not servable (400/404): those read as empty."""
        self._pause()
        try:
            return self._get(self.url(path))
        except http.FetchError as e:
            if e.status in (400, 404):
                return []
            raise

    def walk(self, limit: Optional[int] = None) -> List[Tuple[str, str]]:
        """Depth-first walk of the subject tree. Returns ``[(path, title_hint)]`` of tables; stops early with ``limit``."""
        found: List[Tuple[str, str]] = []

        def rec(path: str) -> None:
            if limit is not None and len(found) >= limit:
                return
            tables, folders = split_nodes(self.list_nodes(path))
            for n in tables:
                if limit is not None and len(found) >= limit:
                    return
                found.append((path.rstrip("/") + "/" + n["id"], n.get("text", "")))
            if limit is not None:
                folders = preferred_first(folders, self.prefer)
            for n in folders:
                rec(path.rstrip("/") + "/" + n["id"])

        rec("")
        return found

    def _post_query(self, url: str, body: Any) -> bytes:
        self._pause()
        return self._post(url, body)

    def get_table(self, path: str, meta: Dict[str, Any], top: Optional[int] = None) -> List[bytes]:
        """CSV byte chunks for a table; splits over time periods (halving on refusal) if the API refuses the size."""
        url = self.url(path)
        try:
            return [self._post_query(url, build_query(meta, top=top))]
        except http.FetchError as e:
            if e.status not in SPLIT_STATUS:
                raise
            tv = time_variable(meta)
            if not tv or len(tv["values"]) < 2:
                raise
            vals = tv["values"]
            out: List[bytes] = []
            step = max(1, len(vals) // 8)
            chunk = step
            i = 0
            while i < len(vals):
                part = vals[i : i + chunk]
                try:
                    out.append(self._post_query(url, build_query(meta, time_values=part)))
                    i += len(part)
                    chunk = step
                except http.FetchError as e2:
                    if e2.status in (400, 403, 413) and len(part) > 1:
                        chunk = max(1, len(part) // 2)
                        continue
                    raise
            return merge_csv_chunks(out)

    def fetch(self, out_dir: Any, limit: Optional[int] = None) -> Dict[str, Any]:
        """Catalogue the tree and save every table as CSV (``limit`` tables, latest periods only, in sample mode)."""
        out_dir = Path(out_dir)
        (out_dir / "data").mkdir(parents=True, exist_ok=True)
        (out_dir / "structure").mkdir(exist_ok=True)
        cat_path = out_dir / "structure" / "tables.jsonl"
        if limit is None and cat_path.exists():
            tables = [json.loads(line) for line in cat_path.read_text(encoding="utf-8").splitlines() if line.strip()]
            tables = [(t["path"], t.get("title", "")) for t in tables]
        else:
            tables = self.walk(limit * 3 if limit is not None else None)
        if not tables:
            raise RuntimeError("no tables found in the PxWeb tree (API changed?)")
        files: List[str] = []
        records = 0
        failed: List[str] = []
        cat: List[Dict[str, Any]] = []
        for path, hint in tables:
            if limit is not None and len(files) >= limit:
                break
            dest = out_dir / "data" / table_file(path)
            try:
                self._pause()
                meta = self._get(self.url(path))
                cells = cell_count(meta)
                cat.append(
                    {"path": path, "title": meta.get("title") or hint, "variables": [v["code"] for v in meta["variables"]], "cells": cells}
                )
                if limit is not None:
                    tv = time_variable(meta)
                    est = cells / max(1, len(tv["values"])) * self.sample_periods if tv else cells
                    if est > SAMPLE_CELL_CAP:
                        continue  # keep the sample small: skip tables whose latest periods are still huge
                if dest.exists() and limit is None:
                    files.append(str(dest))
                    continue
                chunks = self.get_table(path, meta, top=self.sample_periods if limit is not None else None)
            except (http.FetchError, KeyError, ValueError) as e:
                failed.append("%s\t%s" % (path, str(e)[:200]))
                continue
            dest.write_bytes(b"".join(chunks))
            files.append(str(dest))
            records += max(0, dest.read_bytes().count(b"\n") - 1)
        cat_path.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cat) + "\n", encoding="utf-8")
        files.append(str(cat_path))
        if failed:
            (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
        return {
            "files": files,
            "records": records,
            "notes": "%d of %d tables ok (%d failed), %d rows" % (len(tables) - len(failed), len(tables), len(failed), records),
        }

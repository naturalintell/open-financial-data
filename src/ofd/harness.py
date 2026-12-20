"""Run a source's ``fetch()`` against the live source and record what happened.

``./ofd test <id>`` runs the fetcher in a subprocess in sample mode (``limit=N``)
into ``.samples/<id>/`` and writes ``test.json`` next to it. The record is
evidence, not a claim: file sizes, a content preview, timing and any error.
"""

from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import urllib.parse
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Optional

from . import catalog, config, tokens

MARK = "@@OFD_RESULT@@"
TEXT_EXT = {
    ".json",
    ".jsonl",
    ".csv",
    ".tsv",
    ".txt",
    ".xml",
    ".html",
    ".htm",
    ".md",
    ".xbrl",
    ".sgml",
    ".dat",
    ".idx",
    ".yaml",
    ".yml",
    ".ndjson",
    ".rdf",
    ".ttl",
    ".psv",
    ".fwf",
    ".asc",
}
MAX_SAMPLE_BYTES = 80 * 1024 * 1024  # a sample larger than this earns a warning
MIN_SAMPLE_BYTES = 64  # less than this is not data
MEASURE_BUDGET = 3_000_000  # bytes of sample text read to measure bytes-per-token
DEFAULT_SAMPLE_LIMIT = 20
# test.json is committed, so the excerpt it keeps is short: enough to show the sample is data and
# not an error page, too short to republish records. Email addresses in it are masked.
PREVIEW_CHARS = 240
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
EXIT_NEEDS_SETUP = 3


def load_fetcher(source_id: str) -> ModuleType:
    """Import ``sources/<vertical>/<id>/fetch.py`` as a module."""
    path = catalog.fetch_path(source_id)
    spec = importlib.util.spec_from_file_location("ofd_source_" + source_id.replace("-", "_"), str(path))
    if spec is None or spec.loader is None:
        raise ImportError("cannot load %s" % path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(source_id: str, out_dir: Path, limit: Optional[int] = None) -> Dict[str, Any]:
    """Call the source's ``fetch(out_dir, limit)`` in this process and return its result."""
    config.load_env()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result = load_fetcher(source_id).fetch(out_dir, limit=limit)
    return result if isinstance(result, dict) else {}


def child_main(source_id: str, out: str, limit: Optional[int]) -> int:
    """Entry point of the test subprocess: prints one marker line with the outcome."""
    try:
        result = run(source_id, Path(out), limit)
        print(MARK + json.dumps({"ok": True, "result": result}, default=str))
        return 0
    except config.NeedsSetup as e:
        print(MARK + json.dumps({"ok": False, "needs_setup": {"var": e.var, "how": e.how}}))
        return EXIT_NEEDS_SETUP
    except Exception:
        traceback.print_exc()
        return 1


def _is_text(path: Path) -> bool:
    if path.suffix.lower() in TEXT_EXT:
        return True
    try:
        with path.open("rb") as fh:
            chunk = fh.read(2048)
    except OSError:
        return False
    if not chunk or b"\x00" in chunk:
        return False
    try:
        chunk.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return sum(1 for b in chunk if 32 <= b < 127 or b in (9, 10, 13)) / len(chunk) > 0.85


def measure(files: List[Path]) -> Dict[str, Any]:
    """A preview, and bytes-per-token measured on the text files of a sample."""
    budget = MEASURE_BUDGET
    seen_bytes = toks = 0
    preview = ""
    for p in files:
        if budget <= 0:
            break
        if not _is_text(p):
            continue
        with p.open("rb") as fh:
            raw = fh.read(budget)
        budget -= len(raw)
        text = raw.decode("utf-8", errors="ignore")
        if not preview:
            preview = text[: PREVIEW_CHARS * 2]
        if p.suffix.lower() in (".html", ".htm"):
            text = tokens.strip_html(text)
        seen_bytes += len(raw)
        toks += tokens.estimate_text(text)
    out: Dict[str, Any] = {"preview": preview}
    if toks and seen_bytes:
        out["sample_tokens"] = toks
        out["bytes_per_token"] = round(seen_bytes / toks, 2)
    return out


def _relative(text: str) -> str:
    """``text`` with this machine's checkout paths cut down to repo-relative ones, so test.json reads the same everywhere."""
    roots = {str(config.ROOT), str(config.ROOT.resolve()), str(config.PACKAGE_PARENT.parent)}
    for root in sorted(roots, key=len, reverse=True):
        text = text.replace(root + os.sep, "")
    return text


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _secrets(source: Dict[str, Any]) -> List[str]:
    """Values that must never reach test.json: everything in .env, and this source's own keys."""
    values = set()
    env_file = config.ROOT / ".env"
    if env_file.exists():
        values.update(config.parse_env(env_file.read_text(encoding="utf-8-sig")).values())
    for name in (source.get("manual_setup") or {}).get("env") or []:
        values.add(os.environ.get(str(name), ""))
    return sorted((v for v in values if len(v) >= 6), key=len, reverse=True)


def _variants(secrets: List[str]) -> List[str]:
    """Each secret and its URL-encoded forms (``%2B`` and ``+`` for a space), longest first so a long one wins over a prefix."""
    found = set()
    for secret in secrets:
        found.update((secret, urllib.parse.quote(secret, safe=""), urllib.parse.quote_plus(secret)))
    return sorted((v for v in found if v), key=len, reverse=True)


def redact(value: Any, secrets: List[str]) -> Any:
    """``value`` with every secret, and its URL-encoded forms, replaced, through nested lists and dicts."""
    return _redact(value, _variants(secrets))


def _redact(value: Any, variants: List[str]) -> Any:
    if isinstance(value, str):
        for secret in variants:
            value = value.replace(secret, "<redacted>")
        return value
    if isinstance(value, list):
        return [_redact(v, variants) for v in value]
    if isinstance(value, dict):
        return {k: _redact(v, variants) for k, v in value.items()}
    return value


_EXCEPTION_LINE = re.compile(r"^[A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Read|Setup)\b.*")


def headline(error: str, width: int = 160) -> str:
    """One line that says what went wrong: the exception line of a traceback, not the tail of an HTML body."""
    lines = [line.strip() for line in str(error).strip().splitlines() if line.strip()]
    for line in reversed(lines):
        if _EXCEPTION_LINE.match(line):
            return line[:width]
    return lines[-1][:width] if lines else ""


def tidy(record: Dict[str, Any], source: Dict[str, Any]) -> Dict[str, Any]:
    """What every record goes through before it is written: secrets out, excerpt cut and masked, paths relative."""
    record = redact(record, _secrets(source))
    if record.get("preview"):
        record["preview"] = _EMAIL.sub("<email>", str(record["preview"]))[:PREVIEW_CHARS]
    for key in ("error", "notes"):
        if record.get(key):
            record[key] = _relative(str(record[key]))
    return record


def retidy(source_id: str) -> bool:
    """Apply today's :func:`tidy` rules to an existing test.json. Runs nothing; returns True if the file changed."""
    path = catalog.source_dir(source_id) / "test.json"
    try:
        before = path.read_text(encoding="utf-8")
        record = json.loads(before)
    except (OSError, ValueError):
        return False
    after = json.dumps(tidy(record, catalog.load_source(source_id)), indent=2, ensure_ascii=False) + "\n"
    if after != before:
        path.write_text(after, encoding="utf-8")
    return after != before


def _write(source_id: str, record: Dict[str, Any], source: Dict[str, Any]) -> Dict[str, Any]:
    record = tidy(record, source)
    path = catalog.source_dir(source_id) / "test.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record


def test(source_id: str, limit: Optional[int] = None, timeout: int = 300) -> Dict[str, Any]:
    """Run one fetcher live in sample mode, write ``test.json`` and return the record."""
    src = catalog.load_source(source_id)
    fetch_cfg = src.get("fetch") or {}
    declared = fetch_cfg.get("declared")
    record: Dict[str, Any] = {"tested_at": _now(), "python": sys.version.split()[0]}

    if not catalog.has_fetch(source_id):
        record["status"] = "blocked" if declared == "blocked" else "failed"
        record["error"] = fetch_cfg.get("blocked_reason") or "fetch.py is missing"
        return _write(source_id, record, src)

    limit = limit or fetch_cfg.get("sample_limit") or DEFAULT_SAMPLE_LIMIT
    out = config.SAMPLES / source_id
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    record["limit"] = limit
    started = time.time()
    stdout = stderr = ""
    code: Optional[int] = None
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "ofd", "_run", source_id, "--limit", str(limit), "--out", str(out)],
            cwd=str(config.ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
            env=dict(
                os.environ,
                OFD_ROOT=str(config.ROOT),
                PYTHONPATH=os.pathsep.join(filter(None, [str(config.PACKAGE_PARENT), os.environ.get("PYTHONPATH")])),
            ),
        )
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as e:
        partial = e.stderr.decode("utf-8", "ignore") if isinstance(e.stderr, bytes) else (e.stderr or "")
        stderr = "timeout after %ds\n%s" % (timeout, partial)
    record["duration_s"] = round(time.time() - started, 1)

    outcome: Dict[str, Any] = {}
    for line in reversed(stdout.splitlines()):
        if line.startswith(MARK):
            try:
                outcome = json.loads(line[len(MARK) :])
            except ValueError:
                pass
            break

    files = sorted(p for p in out.rglob("*") if p.is_file() and not p.name.endswith(".part"))
    sizes = [(p.relative_to(out).as_posix(), p.stat().st_size) for p in files]
    total = sum(size for _, size in sizes)
    record["n_files"] = len(sizes)
    record["total_bytes"] = total
    record["files"] = [{"name": name, "bytes": size} for name, size in sizes[:15]]
    warnings: List[str] = []

    if outcome.get("needs_setup"):
        record["status"] = "needs_setup"
        record["needs_setup"] = outcome["needs_setup"]
    elif code == 0 and outcome.get("ok") and total >= MIN_SAMPLE_BYTES:
        result = outcome.get("result") or {}
        record["status"] = "passed"
        if result.get("records") is not None:
            record["records"] = result.get("records")
        if result.get("notes"):
            record["notes"] = str(result.get("notes"))[:600]
        record.update(measure(files))
        preview = (record.get("preview") or "").lstrip().lower()
        formats = [str(f).lower() for f in src.get("formats") or []]
        if preview.startswith(("<!doctype html", "<html")) and "html" not in formats:
            warnings.append("sample looks like an HTML page but formats does not include html (error page?)")
        if total > MAX_SAMPLE_BYTES:
            warnings.append("sample is %d MB; keep samples small" % (total // (1024 * 1024)))
        if result.get("records") == 0:
            warnings.append("fetch reported 0 records")
    else:
        record["status"] = "blocked" if declared == "blocked" else "failed"
        if code == 0 and not sizes:
            record["error"] = "fetch() returned without writing any file"
        elif code == 0 and total < MIN_SAMPLE_BYTES:
            record["error"] = "fetch() wrote almost no data (%d bytes)" % total
        else:
            record["error"] = _relative(stderr or stdout or "exit code %s" % code).strip()[-1500:]
    if warnings:
        record["warnings"] = warnings
    return _write(source_id, record, src)

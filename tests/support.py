"""Shared fixtures: a throwaway repository with a few synthetic sources, and a local HTTP server."""

import contextlib
import copy
import json
import shutil
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import tests  # noqa: F401  (puts src/ on sys.path)
from ofd import catalog, config

RECORD = {
    "id": "example-bulk",
    "name": "Example bulk files",
    "vertical": "banking",
    "publisher": "Example Authority",
    "jurisdiction": "US",
    "homepage": "https://example.org/data",
    "description": "One row per bank and quarter. Published by the Example Authority as open bulk files since 2001.",
    "data_types": ["financial statements"],
    "formats": ["csv"],
    "identifiers": ["RSSD"],
    "update_frequency": "quarterly",
    "coverage": {"start": "2001", "end": "present"},
    "access": {"method": "bulk", "auth": "none", "rate_limit": "none stated", "endpoints": ["https://example.org/data/<year>.csv"]},
    "difficulty": {"level": 1, "notes": "Open bulk files."},
    "license": {"name": "CC0", "url": "https://example.org/terms", "redistribution": "yes", "notes": ""},
    "size": {
        "records_estimate": 1000,
        "bytes_estimate": 4000000,
        "tokens_estimate": 1000000,
        "kind": "tabular",
        "corpus_value": "core",
        "unique_fraction": 1.0,
        "overlaps_with": [],
        "method": "24 files x 167 KB measured on the sample, 4 bytes per token.",
        "confidence": "medium",
    },
    "manual_setup": {"required": False, "steps": [], "env": []},
    "prior_art": [],
    "prior_art_searched": "GitHub, PyPI",
    "fetch": {"sample_limit": 2, "full_fetch_notes": "24 files, a few seconds."},
    "edges": [{"to": "example-text", "type": "complements", "via": "", "note": "same publisher"}],
    "leads": [{"name": "Example Authority enforcement orders", "url": "https://example.org/orders", "why": "not catalogued"}],
}

FETCHER = '''"""Fetch {id}: writes two small files without touching the network."""
from pathlib import Path


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i in range(limit or 3):
        path = out_dir / ("part-%d.txt" % i)
        path.write_text("Quarterly report %d: total assets rose and deposits fell.\\n" % i * 40, encoding="utf-8")
        files.append(str(path))
    return {{"files": files, "records": len(files), "notes": "synthetic"}}
'''


def record(source_id, **changes):
    """A valid record with ``changes`` merged in; a dict value updates the nested block."""
    r = copy.deepcopy(RECORD)
    r["id"] = source_id
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(r.get(key), dict):
            r[key].update(value)
        else:
            r[key] = value
    return r


def add_source(root, rec, fetcher=True, test=None):
    folder = Path(root) / "sources" / rec["vertical"] / rec["id"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "source.json").write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    if fetcher:
        (folder / "fetch.py").write_text(FETCHER.format(id=rec["id"]), encoding="utf-8")
    if test is not None:
        (folder / "test.json").write_text(json.dumps(test) + "\n", encoding="utf-8")
    return folder


@contextlib.contextmanager
def repo():
    """A temporary repository that ``ofd`` treats as its own. Yields its root.

    Three sources: a tested bulk source, a prose source that overlaps it, and a blocked one.
    """
    real_taxonomy = config.TAXONOMY.read_text(encoding="utf-8")
    root = Path(tempfile.mkdtemp(prefix="ofd-test-"))
    try:
        (root / "taxonomy.json").write_text(real_taxonomy, encoding="utf-8")
        (root / "README.md").write_text(
            "# Test\n\n<!-- headline:start -->\n<!-- headline:end -->\n\n<!-- stats:start -->\n<!-- stats:end -->\n"
        )
        add_source(
            root, record("example-bulk"), test={"status": "passed", "tested_at": "2026-01-01T00:00:00Z", "total_bytes": 4096, "files": 2}
        )
        add_source(
            root,
            record(
                "example-text",
                name="Example rulebook",
                description="Every rule the Example Authority has issued, as prose. One document per rule, with amendments, since 1990.",
                vertical="regulation",
                jurisdiction="GB",
                size={"kind": "text", "tokens_estimate": 5000000, "unique_fraction": 0.5, "overlaps_with": ["example-bulk"]},
                difficulty={"level": 2},
                manual_setup={"required": True, "steps": ["Get a key at https://example.org/keys"], "env": ["EXAMPLE_API_KEY"]},
                access={"auth": "api_key"},
                edges=[
                    {"to": "example-bulk", "type": "joins_on", "via": "RSSD", "note": ""},
                    {"to": "not-catalogued-yet", "type": "complements"},
                ],
            ),
        )
        add_source(
            root,
            record(
                "example-blocked",
                name="Example paywalled feed",
                description="A commercial feed of the same statements. Listed so the map is complete; it cannot be collected by a script.",
                difficulty={"level": 5},
                license={"redistribution": "no"},
                fetch={"declared": "blocked", "blocked_reason": "Terms forbid automated collection."},
                edges=[{"to": "example-bulk", "type": "complements"}],
            ),
            fetcher=False,
        )
        patches = {
            "ROOT": root,
            "SOURCES": root / "sources",
            "CATALOG": root / "catalog",
            "TAXONOMY": root / "taxonomy.json",
            "COLLECTIONS": root / "collections.json",
            "DATA": root / "data",
            "SAMPLES": root / ".samples",
            "CACHE": root / ".cache",
        }
        with contextlib.ExitStack() as stack:
            for name, value in patches.items():
                stack.enter_context(mock.patch.object(config, name, value))
            catalog.paths(refresh=True)
            yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)
        catalog._paths = None


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.requests.append((self.path, dict(self.headers)))
        answer = self.server.routes.get(self.path.split("?")[0])
        if callable(answer):
            answer = answer(self)
        if answer is None:
            self.send_error(404)
            return
        status, headers, body = answer
        rng = self.headers.get("Range")
        if rng and status == 200 and self.server.ranges:
            first, _, last = rng.split("=")[1].partition("-")
            first = int(first)
            last = min(int(last), len(body) - 1) if last else len(body) - 1
            if first >= len(body):
                self.send_error(416)
                return
            headers = dict(headers, **{"Content-Range": "bytes %d-%d/%d" % (first, last, len(body))})
            status, body = 206, body[first : last + 1]
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_HEAD = do_GET


@contextlib.contextmanager
def server(routes, ranges=True):
    """A local HTTP server. ``routes`` maps a path to (status, headers, body) or to a function of the handler."""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    httpd.routes, httpd.requests, httpd.ranges = routes, [], ranges
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:%d" % httpd.server_address[1], httpd
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)

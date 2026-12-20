"""``./ofd serve``: the viewer on localhost, with its data built live from ``sources/``.

The viewer reads four relative URLs. This server answers them from disk on
every change; ``./ofd site`` writes the same four as static files, so the one
``viewer/index.html`` works in both places.

    data/version.json        fingerprint of sources/ (polled; the graph reloads when it changes)
    data/graph.json          compact graph: every source with the fields needed to draw, filter and search
    data/source/<id>.json    one source in full: record, live test, quality, relationships both ways
    data/code/<id>.txt       the source's fetch.py
"""

from __future__ import annotations

import json
import mimetypes
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Union

from . import catalog, config

_CODE = re.compile(r"^/data/code/([a-z0-9-]+)\.txt$")
_SOURCE = re.compile(r"^/data/source/([a-z0-9-]+)\.json$")
_JSON = "application/json; charset=utf-8"
_TEXT = "text/plain; charset=utf-8"
_lock = threading.Lock()
_cache: Dict[str, Any] = {"version": None, "graph": None, "compact": b""}


def _graph() -> Dict[str, Any]:
    """Build the graph once per change to sources/, not once per request."""
    version = catalog.signature()
    with _lock:
        if _cache["version"] != version:
            g = catalog.build_graph()
            g["version"] = version
            _cache.update(version=version, graph=g, compact=json.dumps(catalog.compact_graph(g), ensure_ascii=False).encode("utf-8"))
        return _cache


class Handler(BaseHTTPRequestHandler):
    server_version = "open-financial-data"

    def log_message(self, fmt: str, *args: Any) -> None:  # quiet: polling would flood the log
        if len(args) > 1 and str(args[1]) not in ("200", "304"):
            super().log_message(fmt, *args)

    def _send(self, code: int, body: Union[str, bytes], ctype: str = _JSON) -> None:
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        try:
            if path == "/data/version.json":
                return self._send(200, json.dumps({"version": catalog.signature(), "live": True}))
            if path == "/data/graph.json":
                return self._send(200, _graph()["compact"])
            m = _SOURCE.match(path)
            if m:
                detail = catalog.source_detail(_graph()["graph"], m.group(1))
                if detail is None:
                    return self._send(404, json.dumps({"error": "unknown source"}))
                return self._send(200, json.dumps(detail, ensure_ascii=False))
            m = _CODE.match(path)
            if m:
                if m.group(1) in catalog.paths() and catalog.has_fetch(m.group(1)):
                    return self._send(200, catalog.fetch_path(m.group(1)).read_text(encoding="utf-8"), _TEXT)
                return self._send(404, "no fetch.py", _TEXT)
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            target = (config.VIEWER / rel).resolve()
            if config.VIEWER.resolve() in target.parents and target.is_file():
                ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                if ctype.startswith("text/") or ctype.endswith(("javascript", "json")):
                    ctype += "; charset=utf-8"
                return self._send(200, target.read_bytes(), ctype)
            return self._send(404, "not found", _TEXT)
        except Exception as e:  # never take the viewer down over one bad file
            return self._send(500, json.dumps({"error": repr(e)}))


def serve(port: int = 4747) -> None:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("open-financial-data viewer: http://localhost:%d  (Ctrl-C to stop)" % port, flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()

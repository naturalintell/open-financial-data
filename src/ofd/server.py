"""``./ofd serve``: the website on localhost, built live from ``sources/``.

Pages come from :class:`ofd.site.Site`, built again whenever a record changes; ``./ofd site``
writes the same pages to files. The scripts on them read these addresses, here and there alike:

    data/version.json        fingerprint of sources/ (polled; an open page reloads when it changes)
    data/index.json          every source in short, for the explorer's search and list
    data/graph.json          every source and link, for the map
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

from . import catalog, config, pages, site

_CODE = re.compile(r"^/data/code/([a-z0-9-]+)\.txt$")
_SOURCE = re.compile(r"^/data/source/([a-z0-9-]+)\.json$")
_JSON = "application/json; charset=utf-8"
_TEXT = "text/plain; charset=utf-8"
_lock = threading.Lock()
_cache: Dict[str, Any] = {"version": None, "graph": None, "compact": b"", "site": None, "index": ""}


def _graph() -> Dict[str, Any]:
    """Build the graph once per change to sources/, not once per request."""
    version = catalog.signature()
    with _lock:
        if _cache["version"] != version:
            g = catalog.build_graph()
            g["version"] = version
            whole = site.Site(g)
            compact = json.dumps(catalog.compact_graph(g), ensure_ascii=False).encode("utf-8")
            _cache.update(version=version, graph=g, compact=compact, site=whole, index=pages.index_json(whole.c))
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
            if path == "/data/index.json":
                return self._send(200, _graph()["index"])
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
            address = path.lstrip("/")
            if address == "" or address.endswith("/"):
                page = _graph()["site"].html(address)
                if page is not None:
                    return self._send(200, page, "text/html; charset=utf-8")
            for folder, rel in ((config.VIEWER, address), (config.ROOT / "docs" / "assets", address[len("docs/assets/") :])):
                if folder != config.VIEWER and not address.startswith("docs/assets/"):
                    continue
                target = (folder / rel).resolve()
                if folder.resolve() in target.parents and target.is_file() and target.suffix != ".html":
                    ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                    if ctype.startswith("text/") or ctype.endswith(("javascript", "json")):
                        ctype += "; charset=utf-8"
                    return self._send(200, target.read_bytes(), ctype)
            return self._send(404, "not found", _TEXT)
        except Exception as e:  # never take the viewer down over one bad file
            return self._send(500, json.dumps({"error": repr(e)}))


class Server(ThreadingHTTPServer):
    request_queue_size = 128  # a page loads a dozen files at once; the default of 5 resets some of them


def serve(port: int = 4747) -> None:
    httpd = Server(("127.0.0.1", port), Handler)
    print("Open Financial Data: http://localhost:%d  (Ctrl-C to stop)" % port, flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()

"""ofd.http against a server on localhost: no request leaves the machine."""

import contextlib
import gzip
import io
import json
import os
import socketserver
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import tests  # noqa: F401
from ofd import config, http
from tests.support import server


class Pure(unittest.TestCase):
    def test_with_params(self):
        self.assertEqual(http.with_params("https://x/y", None), "https://x/y")
        self.assertEqual(http.with_params("https://x/y", {"a": 1, "b": None, "c": ["p", "q"]}), "https://x/y?a=1&c=p&c=q")
        self.assertEqual(http.with_params("https://x/y?z=0", {"a": "b c"}), "https://x/y?z=0&a=b+c")

    def test_user_agent_is_honest_and_never_a_browser(self):
        ua = http.user_agent("https://example.org/data.csv")
        self.assertEqual(ua, http.USER_AGENT)
        self.assertTrue(ua.startswith("open-financial-data/"))
        self.assertIn(config.PROJECT_URL, ua)
        self.assertNotIn("Mozilla", ua)

    def test_contact_hosts_get_the_users_contact_and_no_one_else_does(self):
        with mock.patch.dict(os.environ, {"OFD_CONTACT": "someone@example.org"}):
            for url in ("https://www.sec.gov/Archives/x", "https://data.sec.gov/y", "https://download.bls.gov/pub/z"):
                self.assertEqual(http.user_agent(url), "open-financial-data/%s someone@example.org" % http.VERSION)
            for url in ("https://example.org/", "https://notsec.gov/", "https://sec.gov.example.org/", "https://api.bls.gov/x"):
                self.assertNotIn("someone@example.org", http.user_agent(url))

    def test_contact_host_without_contact_is_needs_setup(self):
        with mock.patch.dict(os.environ, {"OFD_CONTACT": ""}), self.assertRaises(config.NeedsSetup):
            http.user_agent("https://www.sec.gov/")

    def test_backoff(self):
        self.assertEqual(http._backoff(0), 1.5)
        self.assertEqual(http._backoff(2), 6.0)
        self.assertEqual(http._backoff(20), 60.0)
        self.assertEqual(http._backoff(0, "7"), 7.0)
        self.assertEqual(http._backoff(0, "9999"), 60.0)
        self.assertEqual(http._backoff(1, "soon"), 3.0)

    def test_throttle_key_uses_the_longest_configured_domain(self):
        with mock.patch.dict(http.HOST_MIN_INTERVAL, {"example.org": 1.0, "api.example.org": 2.0}):
            self.assertEqual(http._throttle_key("api.example.org"), "api.example.org")
            self.assertEqual(http._throttle_key("v2.api.example.org"), "api.example.org")
            self.assertEqual(http._throttle_key("www.example.org"), "example.org")
            self.assertEqual(http._throttle_key("other.test"), "other.test")

    def test_decompress(self):
        self.assertEqual(http._decompress(gzip.compress(b"abc"), "gzip"), b"abc")
        self.assertEqual(http._decompress(b"plain", ""), b"plain")
        self.assertEqual(http._decompress(b"not gzip", "gzip"), b"not gzip")

    def test_response_text_and_json(self):
        r = http.Response(200, {"content-type": "text/plain; charset=latin-1"}, "u", "café".encode("latin-1"))
        self.assertEqual(r.text, "café")
        self.assertEqual(http.Response(200, {}, "u", b'\xef\xbb\xbf{"a": 1}').json(), {"a": 1})
        self.assertEqual(http.Response(200, {"content-type": "text/html; charset=bogus"}, "u", b"ok").text, "ok")


class Live(unittest.TestCase):
    """Requests to a server in this process."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patches = [
            mock.patch.object(config, "CACHE", Path(self.tmp.name) / "cache"),
            mock.patch.dict(http.HOST_MIN_INTERVAL, {"127.0.0.1": 0.0}),
            mock.patch.object(http.time, "sleep", lambda seconds: self.sleeps.append(seconds)),
        ]
        self.sleeps = []
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_get_json_sends_our_user_agent_and_params(self):
        with server({"/api": (200, {"Content-Type": "application/json"}, b'{"rows": [1, 2]}')}) as (base, httpd):
            self.assertEqual(http.get_json(base + "/api", params={"page": 2}), {"rows": [1, 2]})
        path, headers = httpd.requests[0]
        self.assertEqual(path, "/api?page=2")
        self.assertEqual(headers["User-Agent"], http.USER_AGENT)

    def test_gzip_bodies_are_decoded(self):
        body = gzip.compress(b"hello")
        with server({"/z": (200, {"Content-Encoding": "gzip"}, body)}) as (base, _):
            self.assertEqual(http.get_text(base + "/z"), "hello")

    def test_retries_on_503_then_succeeds(self):
        calls = []

        def flaky(handler):
            calls.append(1)
            return (503, {"Retry-After": "2"}, b"busy") if len(calls) < 3 else (200, {}, b"ok")

        with server({"/flaky": flaky}) as (base, _):
            self.assertEqual(http.get(base + "/flaky").content, b"ok")
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.sleeps, [2.0, 2.0])

    def test_gives_up_with_fetch_error_and_does_not_retry_a_403(self):
        with server({"/no": (403, {}, b"forbidden by policy")}) as (base, httpd), self.assertRaises(http.FetchError) as caught:
            http.get(base + "/no")
        self.assertEqual(caught.exception.status, 403)
        self.assertIn("forbidden by policy", str(caught.exception))
        self.assertEqual(len(httpd.requests), 1)
        with server({"/down": (500, {}, b"")}) as (base, httpd), self.assertRaises(http.FetchError):
            http.get(base + "/down", retries=2)
        self.assertEqual(len(httpd.requests), 3)

    def test_error_message_shows_a_gzipped_error_page_as_one_readable_line(self):
        page = gzip.compress(b"<html>\n  <h1>Access\n denied</h1>\n</html>")
        with server({"/no": (403, {"Content-Encoding": "gzip"}, page)}) as (base, _), self.assertRaises(http.FetchError) as caught:
            http.get(base + "/no")
        self.assertIn("<html> <h1>Access denied</h1> </html>", str(caught.exception))

    def test_max_bytes_reads_only_the_head(self):
        with server({"/big": (200, {}, b"x" * 5000)}) as (base, httpd):
            r = http.get(base + "/big", max_bytes=100)
        self.assertEqual(len(r.content), 100)
        self.assertTrue(r.truncated)
        self.assertEqual(httpd.requests[0][1]["Range"], "bytes=0-99")

    def test_download_writes_atomically_and_resumes(self):
        body = bytes(range(256)) * 40
        dest = Path(self.tmp.name) / "out" / "file.bin"
        with server({"/file": (200, {}, body)}) as (base, httpd):
            got = http.download(base + "/file", dest)
            self.assertEqual(got, {"path": str(dest), "bytes": len(body), "truncated": False})
            self.assertEqual(dest.read_bytes(), body)
            self.assertFalse(dest.with_name("file.bin.part").exists())
            # A partial file left by an interrupted run is completed, not restarted.
            dest.unlink()
            dest.with_name("file.bin.part").write_bytes(body[:1000])
            http.download(base + "/file", dest)
            self.assertEqual(dest.read_bytes(), body)
            self.assertEqual(httpd.requests[-1][1]["Range"], "bytes=1000-")

    def test_download_restarts_when_the_server_ignores_range(self):
        body = b"abcdefghij" * 100
        dest = Path(self.tmp.name) / "norange.bin"
        dest.with_name("norange.bin.part").write_bytes(b"STALE")
        with server({"/file": (200, {}, body)}, ranges=False) as (base, _):
            http.download(base + "/file", dest)
        self.assertEqual(dest.read_bytes(), body)

    def test_download_max_bytes_cuts_the_sample(self):
        dest = Path(self.tmp.name) / "sample.bin"
        with server({"/file": (200, {}, b"y" * 9000)}) as (base, _):
            got = http.download(base + "/file", dest, max_bytes=1234)
        self.assertEqual((got["bytes"], got["truncated"]), (1234, True))

    def test_content_length(self):
        with server({"/file": (200, {}, b"z" * 321)}) as (base, _):
            self.assertEqual(http.content_length(base + "/file"), 321)

    def test_open_remote_zip_reads_one_member_by_range(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("big.csv", "n\n" + "\n".join(str(i) for i in range(50000)))
            z.writestr("small.json", json.dumps({"ok": True}))
        with server({"/a.zip": (200, {}, buf.getvalue())}) as (base, httpd):
            z = http.open_remote_zip(base + "/a.zip")
            self.assertEqual(z.namelist(), ["big.csv", "small.json"])
            self.assertEqual(json.loads(z.read("small.json")), {"ok": True})
        self.assertTrue(all("Range" in headers for _, headers in httpd.requests if _ == "/a.zip"))

    def _short_server(self, body, serve_ranges):
        """A raw server that declares the whole body, sends 400 bytes of the first answer, and hangs up."""
        seen = []

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                request = b""
                while not request.endswith(b"\r\n\r\n"):
                    request += self.rfile.readline()
                rng = [ln for ln in request.decode().split("\r\n") if ln.lower().startswith("range:")]
                seen.append(rng[0] if rng else "")
                if rng and serve_ranges:
                    first = int(rng[0].split("=")[1].split("-")[0])
                    part = body[first:]
                    head = "HTTP/1.1 206 Partial Content\r\nContent-Range: bytes %d-%d/%d\r\n" % (first, len(body) - 1, len(body))
                    self.wfile.write((head + "Content-Length: %d\r\n\r\n" % len(part)).encode() + part)
                else:
                    self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body[:400])
                self.wfile.flush()

        srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return "http://127.0.0.1:%d/f" % srv.server_address[1], seen

    def test_download_that_ends_short_of_its_content_length_resumes(self):
        body = bytes(range(250)) * 4
        url, seen = self._short_server(body, serve_ranges=True)
        dest = Path(self.tmp.name) / "short.bin"
        got = http.download(url, dest)
        self.assertEqual((got["bytes"], dest.read_bytes()), (1000, body))
        self.assertEqual(seen[1], "Range: bytes=400-")

    def test_download_that_stays_short_is_an_error_not_a_success(self):
        url, _ = self._short_server(b"z" * 1000, serve_ranges=False)
        dest = Path(self.tmp.name) / "never.bin"
        with self.assertRaises(http.FetchError):
            http.download(url, dest, retries=1)
        self.assertFalse(dest.exists())

    def test_session_keeps_cookies(self):
        def login(handler):
            return (200, {"Set-Cookie": "sid=abc; Path=/"}, b"hi")

        def data(handler):
            return (200, {}, (handler.headers.get("Cookie") or "none").encode())

        with server({"/start": login, "/data": data}) as (base, _):
            s = http.Session()
            s.get(base + "/start")
            self.assertEqual(s.get_text(base + "/data"), "sid=abc")
            self.assertEqual(http.get_text(base + "/data"), "none")

    @contextlib.contextmanager
    def _redirect_pair(self):
        """Yields a server whose /go redirects to /there on a second server (same IP, other port); both echo their request headers."""

        def echo(handler):
            return (200, {}, json.dumps(dict(handler.headers)).encode())

        with server({"/there": echo}) as (far, _), server({"/same": echo}) as (near, near_httpd):
            near_httpd.routes["/go"] = lambda h: (302, {"Location": far + "/there"}, b"")
            near_httpd.routes["/loop"] = lambda h: (302, {"Location": near + "/same"}, b"")
            yield near

    def test_redirect_to_another_host_drops_credentials_and_contact(self):
        secret = {
            "X-Api-Key": "k-123",
            "Authorization": "Bearer t",
            "Cookie": "a=b",
            "Accept-Language": "en",
            "User-Agent": "me@example.org",
        }
        for call in (http.get, http.Session().get):
            with self._redirect_pair() as near:
                got = {k.lower(): v for k, v in json.loads(call(near + "/go", headers=secret).content).items()}
                for name in ("x-api-key", "authorization", "cookie"):
                    self.assertNotIn(name, got)
                self.assertEqual(got["user-agent"], http.USER_AGENT)
                self.assertEqual(got["accept-language"], "en")

    def test_redirect_on_the_same_host_keeps_headers(self):
        with self._redirect_pair() as near:
            got = json.loads(http.get(near + "/loop", headers={"X-Api-Key": "k-123"}).content)
            self.assertEqual(got["X-Api-Key"], "k-123")

    def test_throttle_spaces_requests_to_one_host(self):
        with mock.patch.dict(http.HOST_MIN_INTERVAL, {"slow.test": 5.0}):
            http.throttle("https://slow.test/a")
            http.throttle("https://api.slow.test/b")
        self.assertEqual(len(self.sleeps), 1)
        self.assertGreater(self.sleeps[0], 4.0)


if __name__ == "__main__":
    unittest.main()

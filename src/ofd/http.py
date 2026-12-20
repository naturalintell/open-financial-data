"""A polite HTTP client for fetchers. Standard library only.

    from ofd import http

    http.get_json(url, params={...})             # small API calls
    http.get_text(url, max_bytes=200_000)        # the first N bytes of a big text file
    http.download(url, dest, max_bytes=None)     # streamed, resumable file download
    z = http.open_remote_zip(url)                # read one member of a multi-GB zip via Range
    s = http.Session()                           # the same calls, sharing cookies

Every request:

* identifies itself honestly. The User-Agent names this project and links to it;
  it never imitates a browser. Hosts that ask for a contact address (sec.gov)
  get ``OFD_CONTACT`` from ``.env``; without it the fetcher raises ``NeedsSetup``.
* is throttled per host, across processes, so parallel fetchers stay polite.
* is retried with backoff on 429 and 5xx, honouring ``Retry-After``.
"""

from __future__ import annotations

import http.client
import http.cookiejar
import io
import json as _json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from pathlib import Path
from typing import Any, Dict, Optional

from . import config

try:  # POSIX: one lock file per host keeps separate processes in step
    import fcntl
except ImportError:  # Windows: throttle within this process only
    fcntl = None  # type: ignore[assignment]

VERSION = "0.1"
USER_AGENT = "open-financial-data/%s (+%s)" % (VERSION, config.PROJECT_URL)

# Minimum seconds between requests to a domain and its subdomains, shared by all local processes.
# Fetchers add their own with set_min_interval() when a publisher documents a limit.
HOST_MIN_INTERVAL: Dict[str, float] = {"sec.gov": 0.15}
DEFAULT_MIN_INTERVAL = 0.2
# Domains that only serve clients which declare a contact address in the User-Agent.
CONTACT_HOSTS = ("sec.gov", "download.bls.gov")
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
# A connection that drops mid-body raises http.client.IncompleteRead, an HTTPException.
_NETWORK_ERRORS = (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError, http.client.HTTPException)

_last_request: Dict[str, float] = {}  # in-process fallback when fcntl is unavailable


class FetchError(Exception):
    """A request failed for good. ``status`` is the HTTP status, or None for a network error."""

    def __init__(self, message: str, status: Optional[int] = None, url: Optional[str] = None):
        super().__init__(message)
        self.status = status
        self.url = url


class Response:
    """A completed response: status, lower-cased headers, final URL and the (decompressed) body."""

    def __init__(self, status: int, headers: Dict[str, str], url: str, content: bytes, truncated: bool = False):
        self.status = status
        self.headers = headers
        self.url = url
        self.content = content
        self.truncated = truncated

    @property
    def text(self) -> str:
        ctype = self.headers.get("content-type", "")
        charset = "utf-8"
        if "charset=" in ctype:
            charset = ctype.split("charset=")[-1].split(";")[0].strip().strip('"') or "utf-8"
        try:
            return self.content.decode(charset, errors="replace")
        except LookupError:
            return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return _json.loads(self.content.decode("utf-8-sig", errors="replace"))


# ---------------------------------------------------------------- identity and politeness


def _hostname(url: str) -> str:
    return (urllib.parse.urlparse(url).hostname or url or "unknown").lower()


def _matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def _throttle_key(host: str) -> str:
    """The configured domain that covers ``host`` (the longest one), or the host itself."""
    covering = [d for d in HOST_MIN_INTERVAL if _matches(host, d)]
    return max(covering, key=len) if covering else host


def set_min_interval(domain: str, seconds: float) -> None:
    """Never send requests to ``domain`` or its subdomains less than ``seconds`` apart."""
    HOST_MIN_INTERVAL[domain.lower()] = float(seconds)


def user_agent(url: str) -> str:
    """The User-Agent for ``url``: the project's, plus the contact address where the host asks for one."""
    host = _hostname(url)
    if any(_matches(host, d) for d in CONTACT_HOSTS):
        contact = config.require(
            "OFD_CONTACT",
            "%s only serves clients that declare a contact email in the User-Agent. "
            "Add OFD_CONTACT=you@example.com to .env (it is sent to %s only)." % (host, ", ".join(CONTACT_HOSTS)),
        )
        # sec.gov documents the form "Name contact@example.com" and answers 403 to anything with a URL in it.
        return "open-financial-data/%s %s" % (VERSION, contact)
    return USER_AGENT


def throttle(url: str) -> None:
    """Wait until this process, and any other on this machine, may send the next request to the host."""
    key = _throttle_key(_hostname(url))
    interval = HOST_MIN_INTERVAL.get(key, DEFAULT_MIN_INTERVAL)
    if fcntl is None:
        wait = _last_request.get(key, 0.0) + interval - time.time()
        if wait > 0:
            time.sleep(wait)
        _last_request[key] = time.time()
        return
    lock_dir = config.CACHE / "throttle"
    lock_dir.mkdir(parents=True, exist_ok=True)
    with open(lock_dir / (key.replace("/", "_").replace(":", "_") + ".lock"), "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.seek(0)
        try:
            last = float(fh.read().strip() or 0)
        except ValueError:
            last = 0.0
        wait = last + interval - time.time()
        if wait > 0:
            time.sleep(wait)
        fh.seek(0)
        fh.truncate()
        fh.write(repr(time.time()))
        fh.flush()


def with_params(url: str, params: Optional[Dict[str, Any]]) -> str:
    """``url`` with ``params`` appended as a query string. None values are dropped."""
    if not params:
        return url
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
    return url + ("&" if "?" in url else "?") + query


def _error_snippet(e: urllib.error.HTTPError, size: int = 200) -> str:
    """The start of an error body as one readable line (error pages are often gzipped HTML)."""
    try:
        raw = e.read(4096)
        encoding = e.headers.get("Content-Encoding", "") if e.headers else ""
        text = _decompress(raw, encoding).decode("utf-8", errors="replace")
    except Exception:
        return ""
    return " ".join(text.split())[:size]


def _decompress(raw: bytes, encoding: str) -> bytes:
    encoding = (encoding or "").lower()
    try:
        if encoding == "gzip":
            return zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
        if encoding == "deflate":
            try:
                return zlib.decompressobj().decompress(raw)
            except zlib.error:
                return zlib.decompressobj(-zlib.MAX_WBITS).decompress(raw)
    except zlib.error:
        pass
    return raw


def _backoff(attempt: int, retry_after: Optional[str] = None) -> float:
    if retry_after and retry_after.isdigit():
        return min(float(retry_after), 60.0)
    return min(1.5 * (2**attempt), 60.0)


# Headers that are safe to send to whichever host a redirect leads to.
_SAFE_REDIRECT_HEADERS = frozenset({"accept", "accept-language", "accept-encoding", "range"})


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow redirects, but not with credentials: on a change of host, drop everything but harmless headers.

    urllib re-sends every header to the new location. An API key in ``headers``, a cookie, or the contact
    address in the sec.gov User-Agent must not reach a different host; that one gets the plain project User-Agent.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is None or urllib.parse.urlparse(req.full_url).netloc.lower() == urllib.parse.urlparse(newurl).netloc.lower():
            return new
        kept = {k: v for k, v in new.header_items() if k.lower() in _SAFE_REDIRECT_HEADERS}
        kept["User-Agent"] = user_agent(newurl)
        new.headers.clear()
        new.unredirected_hdrs.clear()
        for k, v in kept.items():
            new.add_header(k, v)
        return new


_DEFAULT_OPENER = urllib.request.build_opener(_SafeRedirectHandler)


def _open(req: urllib.request.Request, timeout: float, opener: Optional[urllib.request.OpenerDirector]):
    return (opener or _DEFAULT_OPENER).open(req, timeout=timeout)


# ---------------------------------------------------------------- requests


def request(
    url: str,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    data: Any = None,
    json_body: Any = None,
    method: Optional[str] = None,
    timeout: float = 60,
    retries: int = 4,
    max_bytes: Optional[int] = None,
    accept_gzip: bool = True,
    opener: Optional[urllib.request.OpenerDirector] = None,
) -> Response:
    """Perform one HTTP request with throttling and retries.

    ``max_bytes`` stops reading after that many bytes (a Range header is sent, so
    well-behaved servers ship only that much); ``Response.truncated`` says if the
    body was cut. ``data`` is bytes, str or a dict (sent form-encoded);
    ``json_body`` is sent as JSON. Raises ``FetchError`` when the request fails for good.
    """
    full = with_params(url, params)
    h = {"User-Agent": user_agent(full), "Accept": "*/*"}
    if max_bytes:
        h["Range"] = "bytes=0-%d" % (max_bytes - 1)
        h["Accept-Encoding"] = "identity"
    elif accept_gzip:
        h["Accept-Encoding"] = "gzip"
    body = data
    if json_body is not None:
        body = _json.dumps(json_body).encode("utf-8")
        h["Content-Type"] = "application/json"
    elif isinstance(body, dict):
        body = urllib.parse.urlencode(body, doseq=True).encode("utf-8")
        h["Content-Type"] = "application/x-www-form-urlencoded"
    elif isinstance(body, str):
        body = body.encode("utf-8")
    if headers:
        h.update(headers)

    last: Optional[Exception] = None
    for attempt in range(retries + 1):
        throttle(full)
        req = urllib.request.Request(full, data=body, headers=h, method=method)
        try:
            with _open(req, timeout, opener) as r:
                raw = r.read(max_bytes) if max_bytes else r.read()
                hdrs = {k.lower(): v for k, v in r.headers.items()}
                truncated = bool(max_bytes and len(raw) >= max_bytes)
                return Response(r.status, hdrs, r.geturl(), _decompress(raw, hdrs.get("content-encoding", "")), truncated)
        except urllib.error.HTTPError as e:
            if e.code in RETRY_STATUS and attempt < retries:
                time.sleep(_backoff(attempt, e.headers.get("Retry-After") if e.headers else None))
                last = e
                continue
            raise FetchError("HTTP %d for %s: %s" % (e.code, full, _error_snippet(e)), e.code, full) from None
        except _NETWORK_ERRORS as e:
            last = e
            if attempt < retries:
                time.sleep(_backoff(attempt))
                continue
            raise FetchError("network error for %s: %r" % (full, e), None, full) from None
    raise FetchError("gave up on %s: %r" % (full, last), None, full)


def get(url: str, **kw: Any) -> Response:
    return request(url, **kw)


def get_json(url: str, **kw: Any) -> Any:
    return request(url, **kw).json()


def get_text(url: str, **kw: Any) -> str:
    return request(url, **kw).text


def head(url: str, **kw: Any) -> Dict[str, str]:
    """Response headers via HEAD, falling back to a 1-byte ranged GET for servers that refuse HEAD."""
    try:
        return request(url, method="HEAD", retries=1, **kw).headers
    except FetchError:
        return request(url, max_bytes=1, retries=1, **kw).headers


def content_length(url: str, **kw: Any) -> Optional[int]:
    """Size in bytes of a remote file, if the server reports it."""
    try:
        h = request(url, max_bytes=1, retries=1, **kw).headers
        total = h.get("content-range", "").rpartition("/")[2]
        if total.isdigit():
            return int(total)
        h = request(url, method="HEAD", retries=1, **kw).headers
        return int(h["content-length"]) if h.get("content-length", "").isdigit() else None
    except (FetchError, ValueError):
        return None


def download(
    url: str,
    dest: Any,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    max_bytes: Optional[int] = None,
    timeout: float = 120,
    retries: int = 3,
    resume: bool = True,
    chunk: int = 1 << 17,
    opener: Optional[urllib.request.OpenerDirector] = None,
) -> Dict[str, Any]:
    """Stream ``url`` to ``dest``. Returns ``{"path", "bytes", "truncated"}``.

    Data goes to ``dest.part`` and is renamed when complete, so ``dest`` is never a
    half-written file. An interrupted download resumes from ``dest.part`` when the
    server supports Range. ``max_bytes`` caps the download (sample mode): the file
    is cut at that size and ``truncated`` is True.
    """
    full = with_params(url, params)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    last: Optional[Exception] = None
    for attempt in range(retries + 1):
        start = part.stat().st_size if (resume and part.exists()) else 0
        if max_bytes and start >= max_bytes:
            break
        h = {"User-Agent": user_agent(full), "Accept": "*/*", "Accept-Encoding": "identity"}
        if start or max_bytes:
            h["Range"] = "bytes=%d-%s" % (start, str(max_bytes - 1) if max_bytes else "")
        if headers:
            h.update(headers)
        throttle(full)
        req = urllib.request.Request(full, headers=h)
        try:
            with _open(req, timeout, opener) as r:
                if start and r.status != 206:  # server ignored the Range: start over
                    start = 0
                total = start
                eof = False
                with open(part, "ab" if start else "wb") as fh:
                    while True:
                        want = chunk if not max_bytes else min(chunk, max_bytes - total)
                        if want <= 0:
                            break
                        buf = r.read(want)
                        if not buf:
                            eof = True
                            break
                        fh.write(buf)
                        total += len(buf)
                declared = r.headers.get("Content-Length", "")
                if eof and declared.isdigit() and total - start < int(declared):
                    # The server closed early. Raising sends this through the retry path, which resumes from the .part file.
                    raise http.client.IncompleteRead(b"", int(declared) - (total - start))
            break
        except urllib.error.HTTPError as e:
            if e.code == 416 and start:  # the partial file already holds everything
                break
            if e.code in RETRY_STATUS and attempt < retries:
                time.sleep(_backoff(attempt, e.headers.get("Retry-After") if e.headers else None))
                last = e
                continue
            raise FetchError("HTTP %d for %s" % (e.code, full), e.code, full) from None
        except _NETWORK_ERRORS as e:
            last = e
            if attempt < retries:
                time.sleep(_backoff(attempt))
                continue
            raise FetchError("network error for %s: %r" % (full, e), None, full) from None
    if not part.exists():
        raise FetchError("download produced no data for %s (%r)" % (full, last), None, full)
    size = part.stat().st_size
    part.replace(dest)
    return {"path": str(dest), "bytes": size, "truncated": bool(max_bytes and size >= max_bytes)}


class Session:
    """The module's request functions, sharing one cookie jar.

    For publishers whose download is a form flow that sets a session cookie
    (ASP.NET bulk-download pages and the like). Cookies are the ones the site
    itself sets; nothing here logs in or passes a bot check.
    """

    def __init__(self) -> None:
        self.cookies = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(_SafeRedirectHandler, urllib.request.HTTPCookieProcessor(self.cookies))

    def request(self, url: str, **kw: Any) -> Response:
        return request(url, opener=self._opener, **kw)

    get = request

    def get_json(self, url: str, **kw: Any) -> Any:
        return self.request(url, **kw).json()

    def get_text(self, url: str, **kw: Any) -> str:
        return self.request(url, **kw).text

    def download(self, url: str, dest: Any, **kw: Any) -> Dict[str, Any]:
        return download(url, dest, opener=self._opener, **kw)


# ---------------------------------------------------------------- remote zip archives


class RangeFile(io.RawIOBase):
    """A seekable read-only file backed by HTTP Range requests, with a small block cache."""

    def __init__(self, url: str, headers: Optional[Dict[str, str]] = None, block_size: int = 1 << 20, max_blocks: int = 48):
        super().__init__()
        self.url = url
        self._headers = dict(headers or {})
        self._bs = block_size
        self._max_blocks = max_blocks
        self._cache: Dict[int, bytes] = {}
        self._pos = 0
        probe = dict(self._headers)
        probe["Range"] = "bytes=0-0"
        r = request(url, headers=probe, accept_gzip=False)
        total = r.headers.get("content-range", "").rpartition("/")[2]
        if r.status != 206 or not total.isdigit():
            raise FetchError("server does not support HTTP Range requests: %s" % url, r.status, url)
        self.size = int(total)

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            self._pos = offset
        elif whence == io.SEEK_CUR:
            self._pos += offset
        elif whence == io.SEEK_END:
            self._pos = self.size + offset
        self._pos = max(0, min(self._pos, self.size))
        return self._pos

    def _block(self, index: int) -> bytes:
        blk = self._cache.get(index)
        if blk is None:
            lo = index * self._bs
            hi = min(self.size, lo + self._bs) - 1
            h = dict(self._headers)
            h["Range"] = "bytes=%d-%d" % (lo, hi)
            blk = request(self.url, headers=h, accept_gzip=False).content
            if len(self._cache) >= self._max_blocks:
                self._cache.pop(next(iter(self._cache)))  # drop the oldest block
            self._cache[index] = blk
        return blk

    def read(self, n: Optional[int] = -1) -> bytes:
        if n is None or n < 0:
            n = self.size - self._pos
        end = min(self.size, self._pos + n)
        out = bytearray()
        while self._pos < end:
            index = self._pos // self._bs
            blk = self._block(index)
            off = self._pos - index * self._bs
            take = min(end - self._pos, len(blk) - off)
            if take <= 0:
                break
            out += blk[off : off + take]
            self._pos += take
        return bytes(out)

    def readinto(self, b: Any) -> int:
        data = self.read(len(b))
        b[: len(data)] = data
        return len(data)


def open_remote_zip(url: str, headers: Optional[Dict[str, str]] = None) -> zipfile.ZipFile:
    """Open a remote .zip without downloading it: list its members and read just one.

    z = http.open_remote_zip(url)
    with z.open(z.namelist()[0]) as fh:
        first_megabyte = fh.read(1_000_000)
    """
    return zipfile.ZipFile(RangeFile(url, headers=headers))

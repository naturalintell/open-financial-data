"""Fetch bluesky-jetstream-cashtags: public Bluesky posts that mention a cashtag ($AAPL) or a finance keyword, from the
open Jetstream firehose (JSON over WebSocket, no key, no account).

Endpoint: wss://jetstream2.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post[&cursor=<time_us>]
(also jetstream1/2.us-west.bsky.network). Each event: {did, time_us, kind, commit{operation, collection, rkey, record{text,
createdAt, langs, facets, reply, embed}}}. About 300-600 posts per second platform-wide; cashtag posts are a fraction of a
percent. A cursor replays up to ~72 hours, so history before that is NOT reachable here: this source must be run
continuously (or in daily jobs with the saved cursor) to accumulate. Posts are user copyright; Bluesky's terms and the
open AT Protocol make the stream public, but redistribution of the text is the author's call.
Uses only the standard library (socket + ssl) for the WebSocket client.

fetch(out_dir, limit=None)
  limit=N    -> stream until N matching posts are saved or 75 seconds pass (same filter and parser as the full run).
  limit=None -> run for OFD_BSKY_SECONDS (default 3600) per invocation, appending to hourly JSONL files and resuming
                from the last saved time_us cursor; schedule repeatedly.
"""

import base64
import json
import os
import re
import socket
import ssl
import struct
import time
from pathlib import Path

from ofd import http

HOST = "jetstream2.us-east.bsky.network"
CASHTAG = re.compile(r"(?<![A-Za-z0-9])\$[A-Za-z]{1,5}(?![A-Za-z0-9])")
KEYWORDS = re.compile(
    r"\b(stock market|stocks|earnings|fed rate|interest rates?|inflation|S&P ?500|nasdaq|dow jones|bitcoin|"
    r"treasury yields?|ipo|hedge fund|etf|short squeeze|recession|rate cut|fomc|sec filing)\b",
    re.I,
)


def _connect(cursor=None):
    ctx = ssl.create_default_context()
    sock = socket.create_connection((HOST, 443), timeout=30)
    ss = ctx.wrap_socket(sock, server_hostname=HOST)
    key = base64.b64encode(os.urandom(16)).decode()
    path = "/subscribe?wantedCollections=app.bsky.feed.post" + ("&cursor=%d" % cursor if cursor else "")
    ss.sendall(
        (
            "GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\nUser-Agent: %s\r\n\r\n" % (path, HOST, key, http.USER_AGENT)
        ).encode()
    )
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = ss.recv(4096)
        if not chunk:
            raise RuntimeError("websocket closed during handshake")
        buf += chunk
    head, _, rest = buf.partition(b"\r\n\r\n")
    if b" 101 " not in head.split(b"\r\n")[0]:
        raise RuntimeError("websocket upgrade refused: %r" % head[:100])
    ss.settimeout(20)
    return ss, rest


def _messages(ss, data):
    def need(n):
        nonlocal data
        while len(data) < n:
            chunk = ss.recv(65536)
            if not chunk:
                raise EOFError
            data += chunk

    while True:
        need(2)
        b1, b2 = data[0], data[1]
        ln, off = b2 & 0x7F, 2
        if ln == 126:
            need(4)
            ln, off = struct.unpack(">H", data[2:4])[0], 4
        elif ln == 127:
            need(10)
            ln, off = struct.unpack(">Q", data[2:10])[0], 10
        need(off + ln)
        payload, data = data[off : off + ln], data[off + ln :]
        if b1 & 0x0F == 1:
            yield payload
        elif b1 & 0x0F == 8:
            return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    budget = 75 if limit is not None else int(os.environ.get("OFD_BSKY_SECONDS", "3600"))
    cur_file = out_dir / "cursor.txt"
    cursor = int(cur_file.read_text()) if (limit is None and cur_file.exists()) else None
    start, seen, kept, files = time.time(), 0, 0, set()
    last_us = cursor
    ss, rest = _connect(cursor)
    try:
        for raw in _messages(ss, rest):
            if time.time() - start > budget:
                break
            try:
                ev = json.loads(raw)
            except ValueError:
                continue
            last_us = ev.get("time_us", last_us)
            c = ev.get("commit") or {}
            if ev.get("kind") != "commit" or c.get("operation") != "create" or c.get("collection") != "app.bsky.feed.post":
                continue
            seen += 1
            rec = c.get("record") or {}
            text = rec.get("text") or ""
            if not (CASHTAG.search(text) or KEYWORDS.search(text)):
                continue
            hour = time.strftime("%Y%m%d%H", time.gmtime((ev["time_us"] or 0) / 1e6))
            dest = out_dir / ("posts_%s.jsonl" % hour)
            with open(dest, "a") as f:
                f.write(
                    json.dumps(
                        {
                            "did": ev["did"],
                            "time_us": ev["time_us"],
                            "rkey": c.get("rkey"),
                            "createdAt": rec.get("createdAt"),
                            "langs": rec.get("langs"),
                            "text": text,
                            "reply": bool(rec.get("reply")),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            files.add(str(dest))
            kept += 1
            if limit is not None and kept >= limit:
                break
    except (EOFError, socket.timeout, ssl.SSLError):
        pass
    finally:
        ss.close()
    if limit is None and last_us:
        cur_file.write_text(str(last_us))
    return {
        "files": sorted(files),
        "records": kept,
        "notes": "%d finance posts kept of %d posts seen in %.0f s" % (kept, seen, time.time() - start),
    }

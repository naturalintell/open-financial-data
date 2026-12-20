"""Fetch enron-email-corpus-cmu: the Enron email corpus (about 500,000 messages from 150 Enron executives' mailboxes) as
released by the Federal Energy Regulatory Commission during its investigation and curated by Carnegie Mellon University.

Source archive: https://www.cs.cmu.edu/~enron/enron_mail_20150507.tar.gz (443 MB, version of 7 May 2015, maildir layout
<user>/<folder>/<n>.). The tarball streams, so sample mode downloads only the first `limit` MB and reads whole messages
from that prefix; the full run downloads the archive (resumable) and parses everything.

Output: emails.jsonl, one JSON object per message: path, message_id, date, from, to, cc, subject, body (headers other
than those are dropped; bodies are kept as written, quoted replies included).

fetch(out_dir, limit=None)
  limit=N    -> first N megabytes of the tar.gz (about N*3 MB of messages), parsed
  limit=None -> the complete archive
"""

import email
import email.policy
import json
import tarfile
import zlib
from pathlib import Path

from ofd import http

URL = "https://www.cs.cmu.edu/~enron/enron_mail_20150507.tar.gz"


class _Prefix:
    """File-like over a (possibly truncated) gzip file that raises EOF cleanly instead of an error."""

    def __init__(self, path):
        self.f = open(path, "rb")
        self.d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        self.buf = b""
        self.done = False

    def read(self, n=-1):
        while not self.done and (n < 0 or len(self.buf) < n):
            chunk = self.f.read(1 << 20)
            if not chunk:
                self.done = True
                break
            try:
                self.buf += self.d.decompress(chunk)
            except zlib.error:
                self.done = True
                break
        if n < 0:
            out, self.buf = self.buf, b""
        else:
            out, self.buf = self.buf[:n], self.buf[n:]
        return out


def _parse(raw, path):
    msg = email.message_from_bytes(raw, policy=email.policy.compat32)
    body = (
        msg.get_payload(decode=True)
        if not msg.is_multipart()
        else b"\n".join(p.get_payload(decode=True) or b"" for p in msg.walk() if p.get_content_type() == "text/plain")
    )
    body = (body or b"").decode("utf-8", errors="replace").strip()

    def h(name):
        v = msg.get(name)
        return None if v is None else str(v)

    return {
        "path": path,
        "message_id": h("Message-ID"),
        "date": h("Date"),
        "from": h("From"),
        "to": h("To"),
        "cc": h("Cc"),
        "subject": h("Subject"),
        "body": body,
    }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / "enron_mail_20150507.tar.gz"
    http.download(URL, archive, max_bytes=limit * 1_000_000 if limit else None)
    n = 0
    out = out_dir / "emails.jsonl"
    with open(out, "w", encoding="utf-8") as fh:
        try:
            with tarfile.open(fileobj=_Prefix(archive), mode="r|") as tf:
                for m in tf:
                    if not m.isfile():
                        continue
                    f = tf.extractfile(m)
                    try:
                        raw = f.read()
                    except (EOFError, tarfile.ReadError):
                        break
                    if len(raw) != m.size:  # cut off by the sample limit
                        break
                    fh.write(json.dumps(_parse(raw, m.name), ensure_ascii=False) + "\n")
                    n += 1
        except (EOFError, tarfile.ReadError):
            pass
    files = [str(out)]
    if limit is None:
        files.append(str(archive))
    elif archive.exists():
        archive.unlink()  # sample mode keeps only the parsed messages
    return {
        "files": files,
        "records": n,
        "notes": "%d messages parsed from %s" % (n, "the full archive" if limit is None else "the first %d MB of the archive" % limit),
    }

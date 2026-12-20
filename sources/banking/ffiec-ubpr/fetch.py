"""Fetch ffiec-ubpr: Uniform Bank Performance Report ratios for every commercial bank, one zip per quarter (XBRL for UBPR, TSV for Call Reports).

FFIEC Central Data Repository public bulk download page (ASP.NET WebForms, no login, no key).
One quarter takes four requests: GET the page, POST product, POST period, POST format, POST Download.
The page needs its session cookies replayed and the final POST answers with a zip that is streamed
to disk. http.Session keeps cookies but has no streamed POST, so this fetcher keeps its own urllib opener
with a cookie jar (sending http.USER_AGENT) and its own 2 s pause between requests. Protocol logic follows the public client https://github.com/call-report/data-collector (MPL-2.0),
re-implemented here, not copied.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest N quarters (use 1); also extracts the first ~1 MB of two members
                of each zip as plain files so the sample can be read and measured
  limit=None -> every reporting period offered by the page (2001 Q1 to latest), one zip per quarter,
                skipping zips that already exist
"""

import re
import struct
import zlib
import time
import urllib.parse
import urllib.request
import zipfile
from http.cookiejar import CookieJar
from pathlib import Path

from ofd import http

URL = "https://cdr.ffiec.gov/public/PWS/DownloadBulkData.aspx"
P = "ctl00$MainContentHolder$"
PRODUCT = "PerformanceReportingSeriesSinglePeriod"
FORMAT = "XBRLRadiobutton"
PAUSE = 2.0
HEAD_ONLY = True  # sample mode reads just the head of the zip (UBPR zips are ~110 MB)
HEAD_BYTES = 6_000_000


class _Session:
    def __init__(self):
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.opener.addheaders = [("User-Agent", http.USER_AGENT)]
        self.state = ""

    def open(self, data=None, retries=3):
        for attempt in range(retries + 1):
            time.sleep(PAUSE)
            req = urllib.request.Request(
                URL, data=None if data is None else urllib.parse.urlencode(data).encode(), headers={"Referer": URL}
            )
            try:
                return self.opener.open(req, timeout=180)
            except Exception:
                if attempt == retries:
                    raise
                time.sleep(5 * (attempt + 1))

    def page(self, data=None):
        html = self.open(data).read().decode("utf-8", errors="replace")
        if "VIEWSTATE" not in html:
            raise RuntimeError("FFIEC CDR page returned no form state: %s" % html[:200])
        self.state = html
        return html

    def field(self, name):
        return re.search(r'name="%s"[^>]*value="([^"]*)"' % name, self.state).group(1)

    def form(self, **extra):
        d = {
            "__EVENTARGUMENT": "",
            "__VIEWSTATE": self.field("__VIEWSTATE"),
            "__VIEWSTATEGENERATOR": self.field("__VIEWSTATEGENERATOR"),
            P + "ListBox1": PRODUCT,
        }
        d.update(extra)
        return d


def _periods(s):
    s.page()
    html = s.page(s.form(__EVENTTARGET=P + "ListBox1"))
    block = re.search(r'DatesDropDownList".*?>(.*?)</select>', html, re.S)
    if not block:
        raise RuntimeError("no reporting periods offered for " + PRODUCT)
    return re.findall(r'<option[^>]*value="([^"]+)"[^>]*>([^<]+)</option>', block.group(1))  # newest first


def _start_download(s, value, label):
    s.page(s.form(__EVENTTARGET=P + "DatesDropDownList", **{P + "DatesDropDownList": value}))
    s.page(s.form(__EVENTTARGET=P + FORMAT, **{P + "DatesDropDownList": value, P + "FormatType": FORMAT}))
    resp = s.open(s.form(**{P + "DatesDropDownList": value, P + "FormatType": FORMAT, P + "TabStrip1$Download_0": "Download"}))
    if "attachment" not in (resp.headers.get("content-disposition") or ""):
        raise RuntimeError("download for %s did not return a file (content-type %s)" % (label, resp.headers.get("content-type")))
    return resp


def _save(resp, dest):
    tmp = dest.with_name(dest.name + ".part")
    with open(tmp, "wb") as fh:
        while True:
            buf = resp.read(1 << 20)
            if not buf:
                break
            fh.write(buf)
    tmp.replace(dest)


def _head_members(resp, max_bytes, max_members):
    """Read only the first max_bytes of a streamed zip and yield (name, bytes) for the complete members
    in it, by walking local file headers. Lets a sample of a ~100 MB zip cost ~6 MB."""
    buf = resp.read(max_bytes)
    pos, found = 0, 0
    while found < max_members and buf[pos : pos + 4] == b"PK":
        _, flag, method, _, _, _, csize, _, nlen, elen = struct.unpack("<HHHHHIIIHH", buf[pos + 4 : pos + 30])
        name = buf[pos + 30 : pos + 30 + nlen].decode("utf-8", errors="replace")
        start = pos + 30 + nlen + elen
        if method == 8:
            d = zlib.decompressobj(-15)
            try:
                data = d.decompress(buf[start:])
            except zlib.error:
                break
            if not d.eof:
                break
            consumed = len(buf) - start - len(d.unused_data)
            if flag & 8:  # data descriptor follows the compressed data
                consumed += 16 if buf[start + consumed : start + consumed + 4] == b"PK" else 12
        elif method == 0 and csize:
            data, consumed = buf[start : start + csize], csize
            if len(data) < csize:
                break
        else:
            break
        yield name, data
        found += 1
        pos = start + consumed


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    s = _Session()
    periods = _periods(s)
    total_periods = len(periods)
    if limit is not None:
        periods = periods[:limit]
    files, done = [], 0
    for value, label in periods:
        stamp = label.replace("/", "")
        dest = out_dir / ("ubpr_%s.zip" % stamp)
        if limit is not None and HEAD_ONLY:
            # sample of a very large zip: read only its first bytes and keep the complete members
            resp = _start_download(s, value, label)
            for name, data in _head_members(resp, HEAD_BYTES, 3):
                out = out_dir / ("ubpr_%s_sample_%s" % (stamp, re.sub(r"[^A-Za-z0-9._-]+", "_", name)))
                out.write_bytes(data)
                files.append(str(out))
            resp.close()
        else:
            if not dest.exists():
                _save(_start_download(s, value, label), dest)
            files.append(str(dest))
            if limit is not None:
                with zipfile.ZipFile(dest) as z:
                    members = [n for n in z.namelist() if not n.endswith("/") and "readme" not in n.lower()]
                    members.sort(key=lambda n: -z.getinfo(n).file_size)
                    for n in members[:2]:
                        out = out_dir / ("ubpr_%s_sample_%s" % (stamp, re.sub(r"[^A-Za-z0-9._-]+", "_", n)))
                        with z.open(n) as src, open(out, "wb") as fh:
                            fh.write(src.read(1_000_000))
                        files.append(str(out))
        done += 1
    return {
        "files": files,
        "records": done,
        "notes": "records = quarterly zips fetched; the page offers %d reporting periods" % total_periods,
    }

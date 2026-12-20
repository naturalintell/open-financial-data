"""Fetch common-crawl-finance-hosts-index-warc: host-filtered finance pages from Common Crawl.

Route: for each host in HOSTS (regulators, central banks, exchanges, finance publishers and investor-education sites) look
the host up in the crawl's CDX index, then read only those WARC records with HTTP Range requests, and extract the page
body text. No index server is needed: the zipnum index is read straight from data.commoncrawl.org
(cc-index/collections/<crawl>/indexes/cluster.idx is binary-searched with Range requests, then the matching cdx-NNNNN.gz
blocks are read the same way), which is exactly what index.commoncrawl.org does and which keeps working when that
server is overloaded.

  index   : https://data.commoncrawl.org/cc-index/collections/<crawl>/indexes/{cluster.idx,cdx-NNNNN.gz}
  records : https://data.commoncrawl.org/crawl-data/<crawl>/segments/<seg>/warc/<file>.warc.gz   (Range: offset, length)

fetch(out_dir, limit=None)
  limit=N    -> sample: N pages in total, spread over SAMPLE_HOSTS (a few hosts), newest crawl only, same lookups and
                range reads as the full run.
  limit=None -> every host in HOSTS x every crawl in CRAWLS (newest first), 200 text/html captures only, one capture
                per URL (older crawls skipped when the URL was already taken), resumable per host and crawl
                (finished host-crawl files are skipped). Output: one JSON-lines file per host and crawl.
"""

import gzip
import json
import re
import time
import zlib
from http import client as http_client
from html.parser import HTMLParser
from pathlib import Path

from ofd import http

BASE = "https://data.commoncrawl.org/"
CRAWLS = [
    "CC-MAIN-2026-47",
    "CC-MAIN-2026-30",
    "CC-MAIN-2026-17",
    "CC-MAIN-2026-05",
    "CC-MAIN-2025-38",
    "CC-MAIN-2025-21",
    "CC-MAIN-2025-08",
    "CC-MAIN-2024-38",
    "CC-MAIN-2024-18",
    "CC-MAIN-2023-50",
    "CC-MAIN-2023-23",
    "CC-MAIN-2022-49",
    "CC-MAIN-2022-21",
    "CC-MAIN-2021-43",
    "CC-MAIN-2021-17",
    "CC-MAIN-2020-45",
    "CC-MAIN-2020-16",
    "CC-MAIN-2019-47",
    "CC-MAIN-2019-18",
    "CC-MAIN-2018-47",
    "CC-MAIN-2017-47",
    "CC-MAIN-2016-44",
    "CC-MAIN-2015-48",
    "CC-MAIN-2014-52",
    "CC-MAIN-2013-48",
]
# Registrable domains whose pages are finance, economics or business content almost throughout (no general sites).
# sec.gov is left out on purpose: its filings are already collected in full by sec-edgar-filings.
HOSTS = """federalreserve.gov newyorkfed.org stlouisfed.org frbsf.org philadelphiafed.org richmondfed.org minneapolisfed.org
ecb.europa.eu bis.org imf.org worldbank.org oecd.org bankofengland.co.uk fca.org.uk esma.europa.eu eba.europa.eu eiopa.europa.eu
finra.org cftc.gov fdic.gov occ.gov consumerfinance.gov treasury.gov irs.gov sipc.org nasdaq.com nyse.com cmegroup.com
lseg.com ice.com cboe.com fool.com bankrate.com nerdwallet.com investopedia.com thestreet.com marketwatch.com seekingalpha.com
investing.com morningstar.com kiplinger.com benzinga.com investorplace.com valuewalk.com gurufocus.com tipranks.com stockanalysis.com
simplywall.st bogleheads.org economist.com econlib.org mises.org voxeu.org cepr.org nber.org project-syndicate.org coindesk.com
cointelegraph.com creditkarma.com lendingtree.com schwab.com fidelity.com vanguard.com blackrock.com jpmorgan.com
goldmansachs.com morganstanley.com ft.com wsj.com bloomberg.com reuters.com barrons.com cnbc.com forbes.com fortune.com""".split()
SAMPLE_HOSTS = ["federalreserve.gov", "fool.com", "bis.org", "econlib.org", "nerdwallet.com", "finra.org"]
MIN_WORDS = 50


# ---------------------------------------------------------------- index lookup (zipnum cluster.idx + cdx blocks)
def _surt_prefix(domain):
    return ",".join(reversed(domain.lower().split(".")))


def _read_range(url, start, length):
    """Range read with extra retries: data.commoncrawl.org answers 503 SlowDown and drops partial bodies under load."""
    last = None
    for attempt in range(6):
        try:
            r = http.request(
                url, headers={"Range": "bytes=%d-%d" % (start, start + length - 1), "Accept-Encoding": "identity"}, timeout=120
            )
            return r.content
        except (http.FetchError, OSError, http_client.HTTPException) as e:
            last = e
            time.sleep(5 * (attempt + 1))
    raise last


def _cluster_size(crawl):
    return http.content_length(BASE + "cc-index/collections/%s/indexes/cluster.idx" % crawl) or 0


def _first_line_at(url, pos):
    """First whole cluster.idx line that starts after byte `pos`: returns (key, line_start_offset)."""
    chunk = _read_range(url, pos, 4096)
    nl = chunk.find(b"\n")
    if nl < 0:
        return None, pos
    start = pos + nl + 1
    rest = chunk[nl + 1 :]
    end = rest.find(b"\n")
    if end < 0:
        return None, start
    return rest[:end].decode("utf-8", "replace").split(" ", 1)[0], start


def _iter_idx(url, size, start):
    """Yield (key, cdx_file, offset, length) from the cluster.idx line that begins at byte `start`."""
    pos, tail = start, b""
    while pos < size:
        data = tail + _read_range(url, pos, 262144)
        pos += 262144
        *lines, tail = data.split(b"\n")
        for ln in lines:
            parts = ln.decode("utf-8", "replace").split("\t")
            if len(parts) >= 4:
                yield parts[0].split(" ", 1)[0], parts[1], int(parts[2]), int(parts[3])


def _blocks_for(crawl, domain):
    """All cdx blocks (file, offset, length) that may hold `domain` and its subdomains."""
    url = BASE + "cc-index/collections/%s/indexes/cluster.idx" % crawl
    size = _cluster_size(crawl)
    prefix = _surt_prefix(domain)
    lo, hi = 0, size
    while hi - lo > 200000:
        mid = (lo + hi) // 2
        key, start = _first_line_at(url, mid)
        if key is None or key >= prefix:
            hi = mid
        else:
            lo = start
    blocks, prev = [], None
    for key, fname, off, ln in _iter_idx(url, size, lo):
        ref = (fname, off, ln)
        if key.startswith(prefix):
            if prev:
                blocks.append(prev)
                prev = None
            blocks.append(ref)
        elif key >= prefix:
            break
        else:
            prev = ref
    if prev:  # the host's keys all sit inside the block that begins before the next index line
        blocks.append(prev)
    return blocks


def _captures(crawl, domain, max_rows=None, max_blocks=None):
    """Yield CDX records (dict) for 200 text/html captures of the domain and its subdomains."""
    prefix = _surt_prefix(domain)
    n = 0
    for i, (fname, off, ln) in enumerate(_blocks_for(crawl, domain)):
        if max_blocks and i >= max_blocks:
            return
        raw = _read_range(BASE + "cc-index/collections/%s/indexes/%s" % (crawl, fname), off, ln)
        try:
            text = gzip.decompress(raw).decode("utf-8", "replace")
        except (OSError, EOFError, zlib.error):
            continue
        for row in text.split("\n"):
            if not row:
                continue
            try:
                key, ts, js = row.split(" ", 2)
                rec = json.loads(js)
            except ValueError:
                continue
            head = key.split(")", 1)[0]
            if not (head == prefix or head.startswith(prefix + ",")):
                continue
            if rec.get("status") != "200" or "html" not in (rec.get("mime-detected") or rec.get("mime") or ""):
                continue
            rec["timestamp"] = ts
            yield rec
            n += 1
            if max_rows and n >= max_rows:
                return


# ---------------------------------------------------------------- WARC record -> body text
class _Body(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "iframe", "button", "select", "menu"}
    BLOCK = {
        "p",
        "li",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "blockquote",
        "td",
        "th",
        "dd",
        "dt",
        "figcaption",
        "pre",
        "div",
        "br",
        "tr",
        "section",
        "article",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self._in_title = False
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def _body_text(html):
    p = _Body()
    try:
        p.feed(html)
    except Exception:
        pass
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in "".join(p.parts).split("\n")]
    keep = [ln for ln in lines if len(ln.split()) >= 5]
    return p.title.strip(), "\n".join(keep)


def _record(rec, crawl):
    raw = _read_range(BASE + rec["filename"], int(rec["offset"]), int(rec["length"]))
    try:
        data = gzip.decompress(raw)
    except (OSError, EOFError, zlib.error):
        return None
    parts = data.split(b"\r\n\r\n", 2)
    if len(parts) < 3:
        return None
    headers = parts[1].decode("latin-1", "replace")
    m = re.search(r"charset=([\w-]+)", headers, re.I)
    html = parts[2].decode(m.group(1) if m else "utf-8", "replace") if m else parts[2].decode("utf-8", "replace")
    title, text = _body_text(html)
    if len(text.split()) < MIN_WORDS:
        return None
    return {
        "url": rec["url"],
        "crawl": crawl,
        "timestamp": rec["timestamp"],
        "digest": rec.get("digest"),
        "languages": rec.get("languages"),
        "title": title,
        "text": text,
    }


def _host_file(out_dir, host, crawl):
    return out_dir / ("%s__%s.jsonl" % (host, crawl))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        crawl = CRAWLS[2]
        per = max(1, limit // len(SAMPLE_HOSTS))
        for host in SAMPLE_HOSTS:
            dest = _host_file(out_dir, host, crawl)
            got = 0
            with open(dest, "w", encoding="utf-8") as f:
                for rec in _captures(crawl, host, max_rows=per * 3, max_blocks=2):
                    r = _record(rec, crawl)
                    if r:
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                        got += 1
                        if got >= per:
                            break
            n += got
            files.append(str(dest))
        return {
            "files": files,
            "records": n,
            "notes": "%d pages of %d hosts from %s via cluster.idx + cdx block + WARC range reads" % (n, len(SAMPLE_HOSTS), crawl),
        }
    seen = {}
    for crawl in CRAWLS:
        for host in HOSTS:
            dest = _host_file(out_dir, host, crawl)
            urls = seen.setdefault(host, set())
            if dest.exists():
                for ln in open(dest, encoding="utf-8"):
                    urls.add(json.loads(ln)["url"])
                continue
            tmp = dest.with_name(dest.name + ".part")
            with open(tmp, "w", encoding="utf-8") as f:
                for rec in _captures(crawl, host):
                    if rec["url"] in urls:
                        continue
                    r = _record(rec, crawl)
                    if r:
                        urls.add(rec["url"])
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                        n += 1
            tmp.rename(dest)
            files.append(str(dest))
    return {"files": files[:50], "records": n, "notes": "%d pages written" % n}

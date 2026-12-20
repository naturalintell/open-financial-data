"""Fetch irs-form-990-prose: the narrative text of IRS Form 990-series e-filed returns.

Constructed source (method "extract"). Each TEOS zip on irs.gov holds one XML per return. This
fetcher reads the XML and keeps only prose leaves: any element whose text has >= 12 words and
>= 80 characters (Schedule O ExplanationTxt, Part III programme descriptions and mission,
Schedule I/PF grant purposes, governance explanations, ...). Output is JSON lines, one per return:
  {"object_id", "form", "tax_period", "ein", "fields": [{"tag", "text"}, ...]}

  limit=N    -> sample mode: N returns, spread over four zips (newest, middle, oldest, one Deflate64) read by
                HTTP Range (no full download; only zips that accept ranged requests); same parser as the full run.
  limit=None -> every zip listed on the IRS page (2019-present, plus 2017-2018 by name probing; six of them
                are Deflate64, decoded by the pure-Python inflate64 below, slow but standard library),
                downloaded one at a time, parsed, JSONL written, zip deleted (resumable).
"""

import io
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from ofd import http

PAGE = "https://www.irs.gov/charities-non-profits/form-990-series-downloads"
ZIP_RE = re.compile(r"https://apps\.irs\.gov/pub/epostcard/990/xml/(\d{4})/([\w.\-]+\.zip)")
BASE = "https://apps.irs.gov/pub/epostcard/990/xml/%s/%s"
MIN_WORDS, MIN_CHARS = 12, 80


# ---- pure-Python Deflate64 (zip method 9) decoder; zipfile cannot read it ----
_LBASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 3]
_LEXT = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 16]
_DBASE = [
    1,
    2,
    3,
    4,
    5,
    7,
    9,
    13,
    17,
    25,
    33,
    49,
    65,
    97,
    129,
    193,
    257,
    385,
    513,
    769,
    1025,
    1537,
    2049,
    3073,
    4097,
    6145,
    8193,
    12289,
    16385,
    24577,
    32769,
    49153,
]
_DEXT = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13, 14, 14]
_CLORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]


def _table(lengths):
    """Lookup table indexed by the next `maxbits` stream bits (LSB first): (symbol, code length)."""
    maxbits = max(lengths) if any(lengths) else 1
    count = [0] * (maxbits + 2)
    for n in lengths:
        count[n] += 1
    count[0] = 0
    nxt, code = [0] * (maxbits + 2), 0
    for b in range(1, maxbits + 1):
        code = (code + count[b - 1]) << 1
        nxt[b] = code
    table = [None] * (1 << maxbits)
    for sym, n in enumerate(lengths):
        if not n:
            continue
        c = nxt[n]
        nxt[n] += 1
        rev = int(format(c, "0%db" % n)[::-1], 2)
        for i in range(rev, 1 << maxbits, 1 << n):
            table[i] = (sym, n)
    return table, maxbits


_FIXED = None


def inflate64(data):
    """Decode a raw Deflate64 stream (zip compression method 9) to bytes."""
    global _FIXED
    out = bytearray()
    pos, bitbuf, bitcnt = 0, 0, 0
    n = len(data)

    def need(k):
        nonlocal pos, bitbuf, bitcnt
        while bitcnt < k:
            if pos >= n:
                raise ValueError("truncated deflate64 stream")
            bitbuf |= data[pos] << bitcnt
            pos += 1
            bitcnt += 8

    def bits(k):
        nonlocal bitbuf, bitcnt
        if k == 0:
            return 0
        need(k)
        v = bitbuf & ((1 << k) - 1)
        bitbuf >>= k
        bitcnt -= k
        return v

    def sym(tb):
        nonlocal pos, bitbuf, bitcnt
        table, mb = tb
        while bitcnt < mb and pos < n:
            bitbuf |= data[pos] << bitcnt
            pos += 1
            bitcnt += 8
        e = table[bitbuf & ((1 << mb) - 1)]
        if e is None or e[1] > bitcnt:
            raise ValueError("bad huffman code")
        bitbuf >>= e[1]
        bitcnt -= e[1]
        return e[0]

    while True:
        final, btype = bits(1), bits(2)
        if btype == 0:
            bitbuf, bitcnt = 0, 0
            ln = data[pos] | (data[pos + 1] << 8)
            pos += 4
            out += data[pos : pos + ln]
            pos += ln
        elif btype in (1, 2):
            if btype == 1:
                if _FIXED is None:
                    _FIXED = (_table([8] * 144 + [9] * 112 + [7] * 24 + [8] * 8), _table([5] * 32))
                lt, dt = _FIXED
            else:
                hlit, hdist, hclen = bits(5) + 257, bits(5) + 1, bits(4) + 4
                cl = [0] * 19
                for i in range(hclen):
                    cl[_CLORDER[i]] = bits(3)
                ct = _table(cl)
                lens = []
                while len(lens) < hlit + hdist:
                    s = sym(ct)
                    if s < 16:
                        lens.append(s)
                    elif s == 16:
                        lens += [lens[-1]] * (3 + bits(2))
                    elif s == 17:
                        lens += [0] * (3 + bits(3))
                    else:
                        lens += [0] * (11 + bits(7))
                lt, dt = _table(lens[:hlit]), _table(lens[hlit : hlit + hdist])
            while True:
                s = sym(lt)
                if s < 256:
                    out.append(s)
                elif s == 256:
                    break
                else:
                    i = s - 257
                    length = _LBASE[i] + bits(_LEXT[i])
                    d = sym(dt)
                    dist = _DBASE[d] + bits(_DEXT[d])
                    start = len(out) - dist
                    if start < 0:
                        raise ValueError("bad distance")
                    if dist >= length:
                        out += out[start : start + length]
                    else:
                        for _ in range(length):
                            out.append(out[start])
                            start += 1
        else:
            raise ValueError("bad block type")
        if final:
            return bytes(out)


def read_member(z, info):
    """z.read(info), but also for Deflate64 members (method 9) which zipfile cannot decompress."""
    if info.compress_type != 9:
        return z.read(info)
    fp = z.fp
    fp.seek(info.header_offset)
    hdr = fp.read(30)
    skip = 30 + int.from_bytes(hdr[26:28], "little") + int.from_bytes(hdr[28:30], "little")
    fp.seek(info.header_offset + skip)
    return inflate64(fp.read(info.compress_size))


def extract(xml_bytes):
    """Prose fields of one return as (tag, text) pairs plus header facts."""
    fields, head, seen = [], {}, set()
    for _, el in ET.iterparse(io.BytesIO(xml_bytes)):
        tag = el.tag.split("}")[-1]
        t = (el.text or "").strip()
        if tag in ("ReturnTypeCd", "TaxPeriodEndDt", "TaxYr", "EIN") and t and tag not in head:
            head[tag] = t
        if len(t) >= MIN_CHARS and len(t.split()) >= MIN_WORDS:
            text = " ".join(t.split())
            if text not in seen:  # MissionDesc repeats ActivityOrMissionDesc; Schedule O repeats itself
                seen.add(text)
                fields.append({"tag": tag, "text": text})
    return head, fields


def _record(name, xml_bytes):
    head, fields = extract(xml_bytes)
    if not fields:
        return None
    return {
        "object_id": name.rsplit("/", 1)[-1].replace("_public.xml", ""),
        "form": head.get("ReturnTypeCd"),
        "tax_period": head.get("TaxPeriodEndDt") or head.get("TaxYr"),
        "ein": head.get("EIN"),
        "fields": fields,
    }


def _zips():
    found = set(ZIP_RE.findall(http.get_text(PAGE)))
    return sorted(found, reverse=True)


def _legacy():
    out = []
    for year in ("2018", "2017"):
        for name in ["%s_TEOS_XML_CT1.zip" % year] + ["download990xml_%s_%d.zip" % (year, i) for i in range(1, 15)]:
            try:
                http.head(BASE % (year, name))
                out.append((year, name))
            except http.FetchError as e:
                if e.status not in (302, 403, 404):
                    raise
    return out


def _rangeable(year, name):
    """True if the server answers a ranged GET for the zip (it refuses them for some of the large zips)."""
    try:
        http.get(BASE % (year, name), max_bytes=1, retries=0)
        return True
    except http.FetchError:
        return False


def _near(zips, i):
    """The zip at or after position i (neighbours before it as a last resort) that accepts ranged requests."""
    for year, name in zips[i : i + 40] + zips[max(0, i - 12) : i][::-1]:
        if _rangeable(year, name):
            return (year, name)
    return zips[i]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips = _zips()
    if not zips:
        raise http.FetchError("no zip links on %s" % PAGE, None, PAGE)
    files, records, chars, seen = [], 0, 0, 0
    if limit is not None:
        # newest, middle, oldest-with-content, plus a Deflate64 zip (zipfile cannot read those) so the sample proves that path
        # (open_remote_zip needs Range support, which the IRS serves for smaller zips only)
        picks = [_near(zips, 0), _near(zips, len(zips) // 2), _near(zips, len(zips) - 2)]
        picks += [z for z in zips if z[1] == "2020_TEOS_XML_CT1.zip" and _rangeable(*z)]
        picks = list(dict.fromkeys(picks))
        per = max(1, limit // len(picks))
        for year, name in picks:
            z = http.open_remote_zip(BASE % (year, name))
            infos = [i for i in z.infolist() if i.filename.endswith(".xml")]
            step = max(1, len(infos) // per)
            dest = out_dir / ("prose_%s.sample.jsonl" % name.replace(".zip", ""))
            with dest.open("w", encoding="utf-8") as f:
                for info in infos[::step][:per]:
                    seen += 1
                    rec = _record(info.filename, read_member(z, info))
                    if rec:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        records += 1
                        chars += sum(len(x["text"]) for x in rec["fields"])
            files.append(str(dest))
        return {"files": files, "records": records, "notes": "%d returns read, %d with prose, %d prose chars" % (seen, records, chars)}
    zips = sorted(set(zips) | set(_legacy()), reverse=True)
    for year, name in zips:
        dest = out_dir / year / (name.replace(".zip", "") + ".jsonl")
        files.append(str(dest))
        if dest.exists():
            continue
        dest.parent.mkdir(exist_ok=True)
        tmp = out_dir / year / name
        http.download(BASE % (year, name), tmp)
        import zipfile

        with zipfile.ZipFile(tmp) as z, dest.with_suffix(".part").open("w", encoding="utf-8") as f:
            for info in z.infolist():
                if info.filename.endswith(".xml"):
                    try:
                        rec = _record(info.filename, read_member(z, info))
                    except ET.ParseError:
                        continue
                    if rec:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        records += 1
        dest.with_suffix(".part").rename(dest)
        tmp.unlink()
    return {"files": files[:50], "records": records, "notes": "%d zips parsed" % len(zips)}

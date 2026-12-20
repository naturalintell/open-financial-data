"""Fetch parlamint-parliamentary-debates: ParlaMint 5.0 plain-text TEI corpora of 29 parliaments (CLARIN.SI repository, CC BY 4.0).

Handle http://hdl.handle.net/11356/2004 (text version; the linguistically annotated copy 11356/2005 is the same text plus
token annotation and is NOT used). One tgz per parliament: https://www.clarin.si/repository/xmlui/bitstream/handle/11356/2004/ParlaMint-XX.tgz
Each day's transcript is one TEI XML; every <u> (utterance) carries ana="#role topic:<CAP major topic>".

Output: raw/ParlaMint-XX.tgz (the original archive) and speeches/ParlaMint-XX.jsonl, one speech per line with
corpus, date, utterance id, speaker id, role, CAP topic and plain text. The finance/economics subset is topic in
{macro, domes, trade} (Comparative Agendas Project: Macroeconomics, Domestic Commerce incl. banking and finance, Foreign Trade).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ~8 MB of the Latvian archive (a gzip prefix is readable) and its first N speeches
  limit=None -> every corpus, resumable (finished archives are skipped)
"""

import json
import re
import tarfile
from pathlib import Path

from ofd import http

PAGE = "https://www.clarin.si/repository/xmlui/handle/11356/2004"
BASE = "https://www.clarin.si"
U = re.compile(r"<u\b([^>]*)>(.*?)</u>", re.S)
TAG = re.compile(r"<[^>]+>")
SEG = re.compile(r"<seg\b[^>]*>(.*?)</seg>", re.S)


def _links():
    html = http.get_text(PAGE)
    found = {}
    for m in re.finditer(r'href="(/repository/xmlui/bitstream/handle/11356/2004/(ParlaMint-[A-Z-]+)\.tgz\?[^"]*)"', html):
        found[m.group(2)] = BASE + m.group(1).replace("&amp;", "&")
    return found


def _attr(a, name):
    m = re.search(name + r'="([^"]*)"', a)
    return m.group(1) if m else ""


def _speeches(tgz_path, limit):
    """Yield speech dicts from a (possibly truncated) tgz."""
    corpus = Path(tgz_path).name.split(".")[0]
    n = 0
    try:
        with tarfile.open(tgz_path, "r|gz") as tf:
            for member in tf:
                name = member.name
                if not member.isfile() or not re.search(r"ParlaMint-[A-Z-]+_\d{4}-\d\d-\d\d[^/]*\.xml$", name):
                    continue
                data = tf.extractfile(member).read().decode("utf-8", "replace")
                date = re.search(r"_(\d{4}-\d\d-\d\d)", name).group(1)
                for m in U.finditer(data):
                    attrs, body = m.group(1), m.group(2)
                    ana = _attr(attrs, "ana")
                    topic = re.search(r"topic:(\w+)", ana)
                    role = re.search(r"#(chair|regular|guest)\b", ana)
                    segs = SEG.findall(body)
                    text = "\n".join(" ".join(TAG.sub("", s).split()) for s in segs)
                    if not text.strip():
                        continue
                    yield {
                        "corpus": corpus,
                        "date": date,
                        "id": _attr(attrs, "xml:id"),
                        "speaker": _attr(attrs, "who").lstrip("#"),
                        "role": role.group(1) if role else "",
                        "topic": topic.group(1) if topic else "",
                        "text": text,
                    }
                    n += 1
                    if limit is not None and n >= limit:
                        return
    except (tarfile.ReadError, EOFError, OSError):
        return  # truncated sample archive


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "raw").mkdir(parents=True, exist_ok=True)
    (out_dir / "speeches").mkdir(parents=True, exist_ok=True)
    links = _links()
    if not links:
        raise RuntimeError("no ParlaMint tgz links found on %s" % PAGE)
    names = ["ParlaMint-LV"] if limit is not None else sorted(links)
    files, total = [], 0
    for name in names:
        tgz = out_dir / "raw" / (name + ".tgz")
        out = out_dir / "speeches" / (name + ".jsonl")
        if limit is None and out.exists():
            files.append(str(out))
            continue
        if limit is None:
            http.download(links[name], tgz, timeout=600)
        else:
            http.download(links[name], tgz, max_bytes=8_000_000, resume=False)
        rows = 0
        with open(out, "w", encoding="utf-8") as fh:
            for rec in _speeches(tgz, limit):
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                rows += 1
        files.append(str(out))
        total += rows
    return {"files": files, "records": total, "notes": "%d speeches from %d corpora" % (total, len(names))}

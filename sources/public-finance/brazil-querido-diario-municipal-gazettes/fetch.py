"""Fetch brazil-querido-diario-municipal-gazettes: OCR'd full text of Brazilian municipal official gazettes.

Open Knowledge Brasil's Querido Diario publishes, per state and year, one zip of XML files
(one XML per municipality-year) with the full extracted text of every gazette edition:
  https://data.queridodiario.ok.org.br/aggregates/{UF}/{UF}_{YYYY}.zip
The list of available zips (with sizes) comes from the keyless API
  https://queridodiario.ok.org.br/api/aggregates/{UF}

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest zips (the first holds a few municipalities' gazettes)
  limit=None -> every zip of every state and year (about 650 zips, ~14 GB compressed;
                resumable: finished zips are skipped)
"""

import json
import re
import time
import zipfile
from pathlib import Path

from ofd import http

API = "https://queridodiario.ok.org.br/api/aggregates/%s"
DATA = "https://data.queridodiario.ok.org.br/aggregates/%s/%s_%s.zip"
STATES = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()


FIN = re.compile(
    r"licita[cç][aã]o|preg[aã]o|dispensa|contrato|or[cç]amento|cr[eé]dito suplementar|cr[eé]dito adicional|empenho|"
    r"receita|despesa|tribut|IPTU|ISS\b|conv[eê]nio|aditivo|dota[cç][aã]o|R\$|fundo municipal|lei de responsabilidade fiscal|"
    r"d[ií]vida|precat[oó]rio|ata de registro|homologa",
    re.I,
)
DIARIO = re.compile(r"<diario>(.*?)</diario>", re.S)
TAG = lambda t: re.compile(r"<%s>(.*?)</%s>" % (t, t), re.S)


def _finance_chunks(xml, size=1500, min_terms=3):
    """Construction step (extract): per gazette edition keep prose lines (>=30 chars, >=60% letters, no repeated long
    lines) and emit 1,500-character chunks with >=3 distinct finance terms. Yields (edition, date, chunk)."""
    seen = set()
    for d in DIARIO.finditer(xml):
        body = d.group(1)
        c = TAG("conteudo").search(body)
        if not c:
            continue
        ed = (TAG("numero_edicao").search(body) or [None, ""])[1]
        dt = (TAG("data_publicacao").search(body) or [None, ""])[1]
        lines = []
        for ln in c.group(1).splitlines():
            ln = ln.strip()
            if len(ln) < 30 or sum(ch.isalpha() for ch in ln) < 0.6 * len(ln):
                continue
            if len(ln) > 60:
                if ln in seen:
                    continue
                seen.add(ln)
            lines.append(ln)
        text = "\n".join(lines)
        for i in range(0, len(text), size):
            ch = text[i : i + size]
            if len({m.group(0).lower() for m in FIN.finditer(ch)}) >= min_terms:
                yield ed, dt, ch


def _construct(zpath, dest, max_members=None):
    """Write finance prose chunks of one state-year zip to dest (jsonl). Returns number of chunks."""
    n = 0
    with zipfile.ZipFile(zpath) as z, open(dest, "w", encoding="utf-8") as out:
        for name in z.namelist()[:max_members]:
            xml = z.read(name).decode("utf-8", "replace")
            ibge = (TAG("municipio_codigo_ibge").search(xml) or [None, ""])[1]
            for ed, dt, ch in _finance_chunks(xml):
                out.write(json.dumps({"ibge": ibge, "edition": ed, "date": dt, "text": ch}, ensure_ascii=False) + "\n")
                n += 1
    return n


def _listing():
    rows = []
    for uf in STATES:
        data = None
        for attempt in range(6):
            try:
                data = http.get_json(API % uf)
                break
            except http.FetchError as e:
                if e.status in (404, 422):  # state without published aggregates (e.g. AC)
                    break
                if e.status in (520, 522, 524) and attempt < 5:  # transient Cloudflare origin errors
                    time.sleep(5 * (attempt + 1))
                    continue
                raise
        if data is None:
            continue
        for a in data.get("aggregates") or []:
            rows.append((uf, str(a["year"]), float(a.get("file_size_mb") or 0)))
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = _listing()
    rows.sort(key=lambda r: (r[2], r[0], r[1]) if limit else (r[0], r[1]))
    if limit:
        rows = [r for r in rows if r[2] > 3][:limit]  # skip near-empty zips so the sample has text
    files, gazettes, size, chunks = [], 0, 0, 0
    for uf, year, mb in rows:
        dest = out_dir / uf / ("%s_%s.zip" % (uf, year))
        if not dest.exists():
            http.download(DATA % (uf, uf, year), dest, retries=2)
        files.append(str(dest))
        size += dest.stat().st_size
        txt = out_dir / "text" / ("%s_%s.jsonl" % (uf, year))
        if not txt.exists():  # construction step, same code in sample and full mode (resumable)
            txt.parent.mkdir(exist_ok=True)
            tmp = txt.with_suffix(".tmp")
            chunks += _construct(dest, tmp, 3 if limit else None)
            tmp.rename(txt)
            files.append(str(txt))
        if limit:  # sample mode: also unpack the first members so the sample shows the gazette text itself
            with zipfile.ZipFile(dest) as z:
                for name in z.namelist()[:3]:
                    with z.open(name) as fh:
                        head = fh.read(1500000)
                    gazettes += head.count(b"<diario>")
                    ex = out_dir / "extract" / (uf + "_" + year + "_" + Path(name).name)
                    ex.parent.mkdir(exist_ok=True)
                    ex.write_bytes(head)
                    files.append(str(ex))
    (out_dir / "listing.json").write_text(json.dumps(rows), encoding="utf-8")
    return {
        "files": files,
        "records": gazettes,
        "notes": "%d state-year zips, %.1f MB compressed; %d finance chunks written to text/*.jsonl (sample: first 3 members per zip); raw head of members in extract/"
        % (len(rows), size / 1e6, chunks),
    }

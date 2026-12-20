"""Fetch brazil-receita-cnpj-open-data: Receita Federal CNPJ open data (Dados Abertos do CNPJ).

Monthly full snapshot of every Brazilian legal entity and establishment: Empresas (company
master with legal nature, capital, size), Estabelecimentos (establishments: address, CNAE, status,
dates), Socios (partners / shareholders and administrators: QSA), Simples (Simples/MEI regime),
plus code tables. Published as a public Nextcloud share; we use its anonymous WebDAV endpoint
(the share token is the public link id in the URL, not a personal credential).

  share:  https://arquivos.receitafederal.gov.br/index.php/s/YggdBLfdninEJX9
  webdav: https://arquivos.receitafederal.gov.br/public.php/webdav/<YYYY-MM>/<file>.zip
          HTTP Basic user = share token, empty password. CSVs are ';' separated, latin-1, no header.

fetch(out_dir, limit=None)
  limit=N    -> small code tables plus ~N rows read from the first bytes of Socios0.zip
                (zip prefix inflated with zlib after a Range request)
  limit=None -> every file of the newest month (about 8 GB), resumable per file
"""

import base64
import re
import struct
import urllib.request
import zlib
from pathlib import Path

from ofd import http

TOKEN = "YggdBLfdninEJX9"
BASE = "https://arquivos.receitafederal.gov.br/public.php/webdav/"
AUTH = {"Authorization": "Basic " + base64.b64encode((TOKEN + ":").encode()).decode()}
SMALL = ["Cnaes.zip", "Motivos.zip", "Municipios.zip", "Naturezas.zip", "Paises.zip", "Qualificacoes.zip"]


def _propfind(path):
    http.throttle(BASE)
    req = urllib.request.Request(BASE + path, method="PROPFIND", headers={"Depth": "1", "User-Agent": http.user_agent(BASE), **AUTH})
    with urllib.request.urlopen(req, timeout=60) as r:
        xml = r.read().decode("utf-8", "replace")
    out = []
    for it in re.findall(r"<d:response>(.*?)</d:response>", xml, re.S):
        href = re.search(r"<d:href>([^<]*)", it).group(1)
        size = re.search(r"getcontentlength>(\d+)", it)
        out.append((href[len("/public.php/webdav/") :], int(size.group(1)) if size else 0))
    return [o for o in out if o[0]]


def latest_month():
    months = sorted(h.strip("/") for h, _ in _propfind("") if re.fullmatch(r"\d{4}-\d{2}/?", h))
    return months[-1]


def _inflate_prefix(raw):
    method = struct.unpack("<H", raw[8:10])[0]
    nlen, elen = struct.unpack("<HH", raw[26:30])
    body = raw[30 + nlen + elen :]
    return body if method == 0 else zlib.decompressobj(-zlib.MAX_WBITS).decompress(body)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    month = latest_month()
    files = []
    if limit is None:
        for name, size in _propfind(month + "/"):
            if not name.endswith(".zip"):
                continue
            dest = out_dir / month / name.rsplit("/", 1)[-1]
            if dest.exists() and dest.stat().st_size == size:
                files.append(str(dest))
                continue
            http.download(BASE + name, dest, headers=AUTH)
            files.append(str(dest))
        return {"files": files, "records": None, "notes": "month %s, all zips" % month}
    for name in SMALL[:1]:
        dest = out_dir / name
        http.download(BASE + month + "/" + name, dest, headers=AUTH, resume=False)
        files.append(str(dest))
    # Range of 1 byte per ~9 output bytes is generous: Socios rows are ~150 bytes, deflate ~5x
    raw = http.get(BASE + month + "/Socios0.zip", headers=AUTH, max_bytes=max(16384, limit * 60)).content
    text = _inflate_prefix(raw).decode("latin-1")
    lines = text.splitlines()[:limit]
    dest = out_dir / "Socios0.sample.csv"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    files.append(str(dest))
    return {"files": files, "records": len(lines), "notes": "month %s; Socios0 prefix + Cnaes" % month}

"""Fetch taiwan-moj-laws-regulations: Taiwan Ministry of Justice Laws & Regulations Database open data.

Four zip bundles of JSON (keyless, bulk), refreshed weekly:
  https://law.moj.gov.tw/api/ch/law/json     Chinese laws (constitution, acts, with every article)
  https://law.moj.gov.tw/api/ch/order/json   Chinese regulations / orders (incl. Financial Supervisory Commission rules)
  https://law.moj.gov.tw/api/en/law/json     English translations of laws
  https://law.moj.gov.tw/api/en/order/json   English translations of orders
Docs: https://law.moj.gov.tw/api

fetch(out_dir, limit=None)
  limit=N    -> only the English law bundle (smallest useful one), saved raw, and the first N laws previewed to laws_sample.jsonl
  limit=None -> all four zips (about 48 MB), unzipped member files kept inside the zip; resumable (existing zips skipped)
"""

import json
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://law.moj.gov.tw/api/"
BUNDLES = [("en", "law"), ("en", "order"), ("ch", "law"), ("ch", "order")]


def _bundle(lang, kind, out_dir):
    dest = Path(out_dir) / ("%s_%s.zip" % (lang, kind))
    if not dest.exists():
        tmp = dest.with_suffix(".part")
        http.download("%s%s/%s/json" % (BASE, lang, kind), str(tmp))
        tmp.rename(dest)
    return dest


def _items(zpath):
    with zipfile.ZipFile(zpath) as z:
        name = [n for n in z.namelist() if n.endswith(".json")][0]
        data = json.loads(z.read(name).decode("utf-8-sig"))
    return data.get("Laws") or data.get("Orders") or next(v for v in data.values() if isinstance(v, list))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bundles = BUNDLES if limit is None else BUNDLES[:1]
    files = [str(_bundle(l, k, out_dir)) for l, k in bundles]
    n = 0
    if limit is not None:
        items = _items(files[0])
        sample = out_dir / "laws_sample.jsonl"
        with open(sample, "w", encoding="utf-8") as fh:
            for it in items[:limit]:
                fh.write(json.dumps(it, ensure_ascii=False) + "\n")
                n += 1
        files.append(str(sample))
    else:
        n = sum(len(_items(f)) for f in files)
    return {"files": files, "records": n, "notes": "laws/orders bundles, Chinese and English"}

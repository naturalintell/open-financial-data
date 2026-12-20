"""Fetch pleias-open-government-french-admin-sites: French public-sector website crawl (about 370 sites) in Pleias' Open Government
dataset, finance and public-finance hosts only.

Hugging Face dataset AgentPublic/open_government (also PleIAs/open_government and the OpenGovernment slice of PleIAs/common_corpus;
Apache-2.0 card, documents under French Licence Ouverte / public-sector open data). Directory french_admin_site/ holds 200 parquet
files (57.6 GB, about 41,000 documents each in one row group, shuffled across sites). Columns: identifier (urn:uuid), collection,
open_type, license, date, title, creator (the host name), language, word_count, text.

fetch(out_dir, limit=None)
  limit=N    -> about N documents of finance hosts (see FIN_HOSTS) from the first 1,024 rows of random files. The parquet is read with
                HTTP Range requests and the stdlib parquet reader in ofd.kit.parquet (SNAPPY, PLAIN / RLE_DICTIONARY): footer, the creator /
                title / date / word_count columns, and the first ~16 MB of the text column (its dictionary page holds the first 1,024
                documents). Written as JSON lines.
  limit=None -> all 200 parquet files of french_admin_site/ as downloaded (57.6 GB, resumable); filter creator in FIN_HOSTS afterwards
                (needs pyarrow).
"""

import json
import random
from pathlib import Path

from ofd import http
from ofd.kit import huggingface, parquet

REPO = "AgentPublic/open_government"
SUB = "french_admin_site"
# hosts of the crawl that are finance, tax, budget, public-finance or financial-supervision
FIN_HOSTS = {
    "amf-france.org",
    "budget.gouv.fr",
    "economie.gouv.fr",
    "tresor.economie.gouv.fr",
    "igf.finances.gouv.fr",
    "ccomptes.fr",
    "bofip.impots.gouv.fr",
    "bofip-archives.impots.gouv.fr",
    "impots.gouv.fr",
    "banque-france.fr",
    "acpr.banque-france.fr",
    "mediateur-credit.banque-france.fr",
    "afd.fr",
    "www.afd.fr",
    "opendata.afd.fr",
    "banquedesterritoires.fr",
    "caissedesdepots.fr",
    "cor-retraites.fr",
    "aft.gouv.fr",
    "www.aft.gouv.fr",
    "info-financiere.fr",
    "insee.fr",
}
TEXT_PREFIX_BYTES = 16_000_000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = [f for f in http.get_json(huggingface.tree_url(REPO, SUB)) if f.get("path", "").endswith(".parquet")]
    if limit is not None:
        rng = random.Random(11)
        dest = out_dir / "sample.jsonl"
        n = 0
        with open(dest, "w", encoding="utf-8") as out:
            for f in rng.sample(tree, len(tree)):
                if n >= limit:
                    break
                get = parquet.range_reader(huggingface.resolve_url(REPO, f["path"]))
                md = parquet.read_footer(get, f["size"])
                text = parquet.read_column(get, md, 0, "text", max_bytes=TEXT_PREFIX_BYTES)
                k = len(text)
                cols = {c: parquet.read_column(get, md, 0, c)[:k] for c in ("creator", "title", "date", "word_count", "language")}
                for i in range(k):
                    host = (cols["creator"][i] or b"").decode("utf-8", "replace")
                    if host not in FIN_HOSTS:
                        continue
                    out.write(
                        json.dumps(
                            {
                                "creator": host,
                                "title": (cols["title"][i] or b"").decode("utf-8", "replace"),
                                "date": (cols["date"][i] or b"").decode("utf-8", "replace")
                                if isinstance(cols["date"][i], bytes)
                                else cols["date"][i],
                                "language": (cols["language"][i] or b"").decode(),
                                "word_count": cols["word_count"][i],
                                "text": text[i].decode("utf-8", "replace"),
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                    n += 1
                    if n >= limit:
                        break
        return {
            "files": [str(dest)],
            "records": n,
            "notes": "%d documents from finance hosts, first 1,024 rows of random files (Range reads)" % n,
        }
    files = []
    for f in tree:
        dest = out_dir / f["path"]
        if not dest.exists():
            http.download(huggingface.resolve_url(REPO, f["path"]), dest, timeout=1800)
        files.append(str(dest))
    return {"files": files[:50], "records": len(files), "notes": "%d parquet files; filter creator in FIN_HOSTS" % len(files)}

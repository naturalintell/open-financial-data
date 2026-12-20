"""Fetch stackexchange-dumps: Stack Exchange data dump, finance-relevant sites (Quant, Personal Finance & Money,
Economics, Bitcoin, Ethereum, Cryptography excluded), CC BY-SA.

Official quarterly dump is hosted on the Internet Archive item stackexchange_<yyyymmdd> (e.g. stackexchange_20260930):
one <site>.stackexchange.com.7z per site, each holding Posts.xml, Comments.xml, Users.xml, Votes.xml, Tags.xml,
PostHistory.xml, PostLinks.xml, Badges.xml. Posts.xml rows carry Id, PostTypeId, ParentId, AcceptedAnswerId, Score,
Body (HTML), Title, Tags, CreationDate. The helper finds the newest item whose file list contains the sites.

7z is not in the Python standard library: the fetcher saves the raw .7z; unpack later with `7z x` / `bsdtar -xf` (libarchive reads 7z).

fetch(out_dir, limit=None)
  limit=N  -> sample: the N smallest of the chosen sites' .meta archives (default 3: quant.meta, economics.meta, money.meta)
  limit=None -> all SITES (plus their .meta sites), resumable.
"""

from pathlib import Path

from ofd import http

SITES = ["quant", "money", "economics", "bitcoin", "ethereum", "law"]  # law: contracts, securities, tax questions
SAMPLE = ["quant.meta", "economics.meta", "money.meta"]
SEARCH = "https://archive.org/advancedsearch.php"


def _latest_item():
    d = http.get_json(
        SEARCH, params={"q": "identifier:stackexchange_2*", "fl[]": "identifier", "rows": 20, "sort[]": "identifier desc", "output": "json"}
    )
    ids = sorted([x["identifier"] for x in d["response"]["docs"] if x["identifier"].startswith("stackexchange_2")], reverse=True)
    if not ids:
        raise RuntimeError("no stackexchange_<date> item on archive.org")
    return ids[0]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    item = _latest_item()
    meta = http.get_json("https://archive.org/metadata/" + item, timeout=120)
    sizes = {f["name"].split("/")[-1]: int(f.get("size") or 0) for f in meta["files"]}
    names = []
    if limit is not None:
        names = SAMPLE[: max(1, min(limit, len(SAMPLE)))]
    else:
        for s in SITES:
            names += [s, s + ".meta"]
    got = []
    for s in names:
        fn = "%s.stackexchange.com.7z" % s
        dest = out_dir / fn
        if fn not in sizes:
            continue
        if not dest.exists():  # file names inside the item carry the item folder prefix
            http.download("https://archive.org/download/%s/%s/%s" % (item, item, fn), dest, timeout=900)
        got.append(str(dest))
    return {
        "files": got,
        "records": len(got),
        "notes": "item %s; %d site archives (7z), %d bytes" % (item, len(got), sum(sizes[Path(g).name] for g in got)),
    }

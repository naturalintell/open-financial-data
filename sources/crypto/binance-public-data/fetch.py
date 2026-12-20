"""Fetch binance-public-data: Binance's public market-data archive (data.binance.vision).

Zipped CSV files per symbol and period: klines (OHLCV at 1s..1M), trades, aggTrades, funding rates,
book depth/ticker, mark/index/premium price klines, open-interest metrics, liquidation snapshots and options
indices, for spot, USD-M futures (um), COIN-M futures (cm) and options.
Keys are listed through the S3 REST listing at the bucket (anonymous, 1000 keys per page) and each zip
is downloaded unchanged from https://data.binance.vision/<key>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N oldest files of each of six representative BTC datasets (spot klines 1d,
                spot aggTrades, USD-M funding rate, USD-M klines 1d, USD-M daily metrics, options BVOLIndex);
                for each, the first CSV is also unzipped to <name>.head.csv (first 200 KB) so it can be inspected
  limit=None -> every file of every dataset under DATASETS (monthly archives, plus daily files for months that have
                no monthly archive yet, plus the daily-only datasets), resumable (existing files skipped).
                About 6.5 TB zipped. Edit DATASETS or set OFD_BINANCE_ONLY (comma list of key prefixes) to narrow.
"""

import json
import re
import zipfile
from pathlib import Path

from ofd import config, http

LIST_BASE = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
DL_BASE = "https://data.binance.vision/"
_KEY = re.compile(r"<Contents><Key>(.*?)</Key>.*?<Size>(\d+)</Size>", re.S)

# (monthly prefix or None, daily prefix or None). Monthly takes precedence; daily fills months not yet in monthly.
DATASETS = []
for _m in ("spot", "futures/um", "futures/cm"):
    for _d in ("klines", "trades", "aggTrades"):
        DATASETS.append(("data/%s/monthly/%s/" % (_m, _d), "data/%s/daily/%s/" % (_m, _d)))
for _m in ("futures/um", "futures/cm"):
    for _d in ("fundingRate", "bookTicker", "indexPriceKlines", "markPriceKlines", "premiumIndexKlines"):
        DATASETS.append(("data/%s/monthly/%s/" % (_m, _d), "data/%s/daily/%s/" % (_m, _d)))
    for _d in ("bookDepth", "metrics", "liquidationSnapshot"):
        DATASETS.append((None, "data/%s/daily/%s/" % (_m, _d)))
for _d in ("BVOLIndex", "EOHSummary"):
    DATASETS.append((None, "data/option/daily/%s/" % _d))

SAMPLE_SCOPES = [
    "data/spot/monthly/klines/BTCUSDT/1d/",
    "data/spot/monthly/aggTrades/BTCUSDT/",
    "data/futures/um/monthly/fundingRate/BTCUSDT/",
    "data/futures/um/monthly/klines/BTCUSDT/1d/",
    "data/futures/um/daily/metrics/BTCUSDT/",
    "data/option/daily/BVOLIndex/BTCBVOLUSDT/",
]


def list_keys(prefix, max_objects=None):
    """Yield (key, size) for .zip objects under prefix (S3 ListObjects v1, marker paging)."""
    marker, seen = None, 0
    while True:
        params = {"prefix": prefix, "max-keys": 1000}
        if marker:
            params["marker"] = marker
        xml = http.get_text(LIST_BASE, params=params)
        rows = _KEY.findall(xml)
        for key, size in rows:
            if key.endswith(".zip"):
                yield key, int(size)
                seen += 1
                if max_objects and seen >= max_objects:
                    return
        if "<IsTruncated>true</IsTruncated>" not in xml or not rows:
            return
        marker = rows[-1][0]


def _month_of(key):
    m = re.search(r"(\d{4}-\d{2})(?:-\d{2})?\.zip$", key)
    return m.group(1) if m else None


def _series_of(key, prefix):
    """symbol[/interval] part of a key, used to match daily files with monthly ones."""
    rest = key[len(prefix) :]
    return rest.rsplit("/", 1)[0]


def _download(key, size, out_dir, files):
    dest = out_dir / key
    if not (dest.exists() and dest.stat().st_size == size):
        http.download(DL_BASE + key, dest)
    files.append(str(dest))
    return dest


def _preview(zip_path, limit_bytes=200_000):
    with zipfile.ZipFile(zip_path) as z:
        name = z.namelist()[0]
        with z.open(name) as fh:
            head = fh.read(limit_bytes)
    cut = head.rfind(b"\n")
    out = Path(str(zip_path) + ".head.csv")
    out.write_bytes(head[: cut + 1] if cut > 0 else head)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, total = [], 0, 0
    if limit is not None:
        for scope in SAMPLE_SCOPES:
            for key, size in list_keys(scope, max_objects=limit):
                dest = _download(key, size, out_dir, files)
                files.append(str(_preview(dest)))
                n += 1
                total += size
        return {"files": files, "records": n, "notes": "%d zips, %.1f KB; first CSV of each also unzipped as .head.csv" % (n, total / 1e3)}

    only = [p.strip() for p in (config.get("OFD_BINANCE_ONLY") or "").split(",") if p.strip()]
    manifest = open(out_dir / "manifest.jsonl", "a", encoding="utf-8")
    for monthly, daily in DATASETS:
        if only and not any((monthly or daily).startswith(o) or o.startswith(monthly or daily) for o in only):
            continue
        have = set()
        if monthly:
            for key, size in list_keys(monthly):
                have.add((_series_of(key, monthly), _month_of(key)))
                _download(key, size, out_dir, files)
                manifest.write(json.dumps({"key": key, "bytes": size}) + "\n")
                n += 1
        if daily:
            for key, size in list_keys(daily):
                if monthly and (_series_of(key, daily), _month_of(key)) in have:
                    continue
                _download(key, size, out_dir, files)
                manifest.write(json.dumps({"key": key, "bytes": size}) + "\n")
                n += 1
        manifest.flush()
    manifest.close()
    return {"files": files[:20], "records": n, "notes": "%d zip files downloaded or already present" % n}

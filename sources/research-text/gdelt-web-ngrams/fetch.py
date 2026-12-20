"""Fetch gdelt-web-ngrams: GDELT Web News NGrams 3.0, per-15-minute word and phrase counts over global online news.

MASTERFILELIST: http://data.gdeltproject.org/gdeltv3/web/ngrams/MASTERFILELIST.TXT (one URL per line, 3 files per
15-minute slice since 2019-01-01: <ts>.1gram.txt.gz, <ts>.2gram.txt.gz, <ts>.chargram.txt.gz). Keyless.
Rows are tab-separated: timestamp, language, ngram, count.

fetch(out_dir, limit=None)
  limit=N    -> N slices (spread evenly over the master list, all three file types each) for 1gram + 2gram files.
  limit=None -> every file in the master list, resumable (~830k files).
"""

import subprocess
from pathlib import Path

from ofd import http

MASTER = "http://data.gdeltproject.org/gdeltv3/web/ngrams/MASTERFILELIST.TXT"


def _curl(url, *extra):
    # data.gdeltproject.org answers only TLS 1.3. Python builds linked to LibreSSL 2.8 (the macOS system python 3.9)
    # cannot negotiate it, so on those builds fall back to the system curl: same URL, same file, same User-Agent.
    return subprocess.run(["curl", "-sL", "--fail", "-A", http.USER_AGENT, *extra, url], check=True, capture_output=True)


def _get_text(url):
    try:
        return http.get_text(url, timeout=180)
    except http.FetchError as e:
        if "SSL" not in str(e):
            raise
        return _curl(url, "--max-time", "300").stdout.decode()


def _download(url, dest):
    try:
        http.download(url, dest, timeout=300)
    except http.FetchError as e:
        if "SSL" not in str(e):
            raise
        tmp = Path(str(dest) + ".part")
        _curl(url, "--max-time", "600", "-o", str(tmp))
        tmp.rename(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = [u.strip() for u in _get_text(MASTER).splitlines() if u.strip()]
    if limit is not None:
        grams = [u for u in urls if u.endswith(".1gram.txt.gz") or u.endswith(".2gram.txt.gz")]
        step = max(1, len(grams) // (2 * max(1, limit)))
        urls = grams[::step][: 2 * limit]
    files = []
    for u in urls:
        dest = out_dir / u.rsplit("/", 1)[-1]
        if dest.exists():
            continue
        _download(u, dest)
        files.append(str(dest))
    return {"files": files[:40], "records": len(urls), "notes": "%d count files of %d listed in MASTERFILELIST" % (len(files), len(urls))}

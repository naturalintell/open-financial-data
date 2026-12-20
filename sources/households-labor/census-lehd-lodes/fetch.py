"""Fetch census-lehd-lodes: LEHD Origin-Destination Employment Statistics (LODES8), block-level.

Layout on lehd.ces.census.gov/data/lodes/LODES8/{st}/ (st = 2-letter state, lower case):
  od/{st}_od_main_{JT}_{yyyy}.csv.gz   residence block -> workplace block job counts, jobs with both ends in the state
  od/{st}_od_aux_{JT}_{yyyy}.csv.gz    same, residence outside the state
  rac/{st}_rac_S{SEG}_{JT}_{yyyy}.csv.gz  jobs by residence block (age, earnings, industry, race, education, sex bins)
  wac/{st}_wac_S{SEG}_{JT}_{yyyy}.csv.gz  jobs by workplace block (age, earnings, industry, firm age/size bins)
  {st}_xwalk.csv.gz                    block -> tract, county, CBSA, ... crosswalk
JT00 = all jobs; JT01-JT05 are subsets (primary, private, federal, ...). SEG: S000 = all workers, SA01.. = age, SE01.. = earnings, SI01.. = industry.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: Rhode Island, newest year, first N rows of od main, rac S000 and wac S000 (read from the
                first ~600 KB of each gzip via Range), plus the whole RI crosswalk
  limit=None -> every state, every year, od main/aux + rac + wac for JOB_TYPES x SEGMENTS, plus crosswalks;
                resumable (existing files skipped)
"""

import re
import zlib
from pathlib import Path

from ofd import http

BASE = "https://lehd.ces.census.gov/data/lodes/LODES8/"
JOB_TYPES = ["JT00"]  # JT01-JT05 are subsets of JT00; add them for the ~4x larger complete set
SEGMENTS = ["S000"]  # S000 = all workers; add SA01..SA03, SE01..SE03, SI01..SI03 for the cuts
SAMPLE_STATE = "ri"


def _list(url):
    return re.findall(r'<a href="([^"?/][^"]*)"', http.get_text(url))


def _states():
    return [h.rstrip("/") for h in re.findall(r'<a href="([a-z]{2}/)"', http.get_text(BASE)) if h != "us/"]


def _partial_gz_lines(url, max_bytes, limit):
    """First `limit` text lines (header + rows) of a gzip file, from its first max_bytes bytes."""
    raw = http.get(url, max_bytes=max_bytes).content
    text = zlib.decompressobj(31).decompress(raw).decode("utf-8", errors="replace")
    return text.split("\n")[: limit + 1]


def _wanted(name):
    m = re.match(r"[a-z]{2}_(od|rac|wac)_(?:main_|aux_|S\w+_)", name)
    if not m or not name.endswith(".csv.gz"):
        return False
    jt = re.search(r"_(JT\d\d)_", name)
    if not jt or jt.group(1) not in JOB_TYPES:
        return False
    seg = re.search(r"_(S[A-Z]\d\d|S000)_", name)
    return m.group(1) == "od" or (seg and seg.group(1) in SEGMENTS)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        st = SAMPLE_STATE
        x = out_dir / ("%s_xwalk.csv.gz" % st)
        http.download(BASE + "%s/%s_xwalk.csv.gz" % (st, st), x)
        files.append(str(x))
        for kind in ("od", "rac", "wac"):
            names = sorted(n for n in _list(BASE + "%s/%s/" % (st, kind)) if _wanted(n))
            name = names[-1]  # newest year of the last matching series (od: main before aux sorts earlier)
            if kind == "od":
                name = [n for n in names if "_od_main_" in n][-1]
            lines = _partial_gz_lines(BASE + "%s/%s/%s" % (st, kind, name), 700_000, limit)
            dest = out_dir / (name[:-3])
            dest.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")  # drop the cut-off last line
            rows += len(lines) - 2
            files.append(str(dest))
        return {"files": files, "records": rows, "notes": "sample from %s only; full run covers %d states" % (st.upper(), len(_states()))}
    n = 0
    for st in _states():
        for kind in ("od", "rac", "wac"):
            for name in _list(BASE + "%s/%s/" % (st, kind)):
                if not _wanted(name):
                    continue
                dest = out_dir / st / kind / name
                if not dest.exists():
                    http.download(BASE + "%s/%s/%s" % (st, kind, name), dest)
                files.append(str(dest))
                n += 1
        x = out_dir / st / ("%s_xwalk.csv.gz" % st)
        if not x.exists():
            http.download(BASE + "%s/%s_xwalk.csv.gz" % (st, st), x)
    return {"files": files[:20], "records": 0, "notes": "%d files downloaded" % n}

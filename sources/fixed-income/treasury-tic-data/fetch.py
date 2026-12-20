"""Fetch treasury-tic-data: Treasury International Capital (TIC) system data files.

Foreign holdings of US Treasury and other securities and cross-border portfolio flows, published by the
Treasury as flat files on ticdata.treasury.gov:
  mfh.txt, mfhhis01.txt           major foreign holders of Treasury securities (current table, history from 1977)
  slt_table1..6.txt, slt1d-3d.txt  monthly SLT: long-term US/foreign securities held and transacted, by country
  s1_globl.csv                    monthly purchases and sales of long-term securities by country (TIC Form S)
  shlhistdat.csv/.txt             annual survey of foreign holdings (SHL) history by country and security type
Files are small (about 6.4 MB together). Keyless.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N files in the order listed above
  limit=None -> all files
"""

from pathlib import Path

from ofd import http

BASE = "https://ticdata.treasury.gov/resource-center/data-chart-center/tic/Documents/"
PUBLISH = "https://ticdata.treasury.gov/Publish/"
FILES = [
    (PUBLISH + "mfh.txt", "mfh.txt"),
    (PUBLISH + "mfhhis01.txt", "mfhhis01.txt"),
    (BASE + "slt_table1.txt", "slt_table1.txt"),
    (BASE + "slt_table2.txt", "slt_table2.txt"),
    (BASE + "slt_table3.txt", "slt_table3.txt"),
    (BASE + "slt_table4.txt", "slt_table4.txt"),
    (BASE + "slt_table5.txt", "slt_table5.txt"),
    (BASE + "slt_table6.txt", "slt_table6.txt"),
    (BASE + "slt1d.txt", "slt1d.txt"),
    (BASE + "slt2d.txt", "slt2d.txt"),
    (BASE + "slt3d.txt", "slt3d.txt"),
    (BASE + "s1_globl.csv", "s1_globl.csv"),
    (BASE + "shlhistdat.csv", "shlhistdat.csv"),
    (BASE + "shlhistdat.txt", "shlhistdat.txt"),
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = FILES if limit is None else FILES[:limit]
    files, lines = [], 0
    for url, name in todo:
        dest = out_dir / name
        resp = http.get(url)
        if resp.content[:5].lower() in (b"<!doc", b"<html"):
            raise http.FetchError("got an HTML page instead of data for %s" % url, resp.status, url)
        dest.write_bytes(resp.content)
        files.append(str(dest))
        lines += resp.content.count(b"\n")
    return {"files": files, "records": lines, "notes": "records = text lines in %d files" % len(files)}

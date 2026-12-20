"""Fetch esma-firds-fitrs: ESMA FIRDS (instrument reference data) and FITRS (MiFID II transparency results).

ESMA's register portal publishes, as zipped XML:
  FIRDS  https://firds.esma.europa.eu/firds/...   every financial instrument admitted to trading or
         traded on an EU/EEA venue, with ISIN, CFI, issuer LEI, trading venue MIC, terms and
         (for derivatives) underlying and maturity. Files: FULINS_{C,D,E,F,H,I,J,O,R,S}_YYYYMMDD_NofM
         weekly full snapshots by CFI class, DLTINS_YYYYMMDD_NofM daily deltas, FULCAN cancellations.
  FITRS  https://fitrs.esma.europa.eu/fitrs/...   MiFID II/MiFIR transparency calculations per
         instrument: equity (FULECR/DLTECR) and non-equity (FULNCR/DLTNCR: liquidity assessment,
         pre/post-trade thresholds, volumes, trades) for bonds, derivatives, ETCs, emission allowances.
The file lists come from the keyless Solr indexes behind registers.esma.europa.eu
  .../solr/esma_registers_firds_files/select   and   .../solr/esma_registers_fitrs_files/select

fetch(out_dir, limit=None)
  limit=N    -> sample mode: for each of four groups (FIRDS daily delta, FIRDS full snapshot, FITRS
                non-equity delta, FITRS equity full) the N newest files, first 2 MB of XML each, read
                from the remote zip through HTTP Range requests (nothing is downloaded whole)
  limit=None -> the non-redundant set: every delta file (DLTINS, DLTNCR, DLTECR), every cancellation file
                (FULCAN) and only the newest publication date of the weekly/periodic full snapshots
                (FULINS_*, FULNCR, FULECR). Set ESMA_ALL_SNAPSHOTS=1 in .env to also download every older
                full snapshot (about 20 TB of XML, mostly repeated content). Resumable, existing files skipped.
Run the full fetch with the XML left zipped; each zip holds exactly one XML file.
"""

import json
from pathlib import Path

from ofd import config, http

SOLR = "https://registers.esma.europa.eu/solr/esma_registers_%s_files/select"
HEAD_BYTES = 2_000_000


def _all_files(core):
    docs, start = [], 0
    while True:
        r = http.get_json(SOLR % core, params={"q": "*:*", "wt": "json", "rows": 5000, "start": start, "fq": "file_name:*"})
        batch = r["response"]["docs"]
        docs += [d for d in batch if d.get("file_name") and d.get("download_link")]
        start += 5000
        if start >= r["response"]["numFound"]:
            return docs


def _day(d):
    n = d["file_name"].split("_")
    for part in n[1:4]:
        if len(part) == 8 and part.isdigit():
            return part
    return "00000000"


def _group(name):
    return name.split("_")[0]  # FULINS, DLTINS, FULCAN, FULNCR, DLTNCR, FULECR, DLTECR, ...


def _read_head(url, nbytes):
    z = http.open_remote_zip(url)
    member = z.namelist()[0]
    with z.open(member) as fh:
        return member, fh.read(nbytes)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    firds = _all_files("firds")
    fitrs = _all_files("fitrs")
    allfiles = firds + fitrs
    if not allfiles:
        raise RuntimeError("ESMA Solr file indexes returned nothing")
    (out_dir / "file_index_counts.json").write_text(
        json.dumps(
            {
                "firds_files": len(firds),
                "fitrs_files": len(fitrs),
                "by_group": {
                    g: sum(1 for d in allfiles if _group(d["file_name"]) == g) for g in sorted({_group(d["file_name"]) for d in allfiles})
                },
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    files, n = [str(out_dir / "file_index_counts.json")], 0
    if limit is not None:
        picks = []
        for grp in ("DLTINS", "FULINS", "DLTNCR", "FULECR"):
            sel = sorted((d for d in allfiles if _group(d["file_name"]) == grp), key=lambda d: (_day(d), d["file_name"]), reverse=True)
            picks += sel[:limit]
        for d in picks:
            member, data = _read_head(d["download_link"], HEAD_BYTES)
            dest = out_dir / "head" / (member + ".head.xml")
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(data)
            files.append(str(dest))
            n += 1
        return {
            "files": files,
            "records": n,
            "notes": "first %d bytes of %d files; index: %d FIRDS + %d FITRS files" % (HEAD_BYTES, n, len(firds), len(fitrs)),
        }
    keep_all = config.get("ESMA_ALL_SNAPSHOTS") in ("1", "true", "yes")
    newest = {}
    for d in allfiles:
        g = _group(d["file_name"])
        if g.startswith("FUL") and g != "FULCAN":
            key = d["file_name"].split("_")[0] + (
                "_" + d["file_name"].split("_")[1]
                if g == "FULINS" or (g in ("FULNCR", "FULECR") and len(d["file_name"].split("_")) > 3)
                else ""
            )
            newest[key] = max(newest.get(key, "0"), _day(d))
    for d in sorted(allfiles, key=lambda d: (_day(d), d["file_name"]), reverse=True):
        g = _group(d["file_name"])
        if g.startswith("FUL") and g != "FULCAN" and not keep_all:
            parts = d["file_name"].split("_")
            key = parts[0] + ("_" + parts[1] if g == "FULINS" or (g in ("FULNCR", "FULECR") and len(parts) > 3) else "")
            if _day(d) != newest.get(key):
                continue
        sub = "firds" if "firds.esma" in d["download_link"] else "fitrs"
        dest = out_dir / sub / d["file_name"]
        if not dest.exists():
            http.download(d["download_link"], dest, retries=3)
        files.append(str(dest))
        n += 1
    return {
        "files": files[:40],
        "records": n,
        "notes": "%d zips (deltas + newest snapshots%s)" % (n, ", all snapshots" if keep_all else ""),
    }

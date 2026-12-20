"""Fetch japan-fsa-edinet-xbrl-taxonomy: the Japan FSA EDINET XBRL taxonomy (annual releases, zip).

Each release is one page on www.fsa.go.jp/search/<release-date>/ whose file 1c_Taxonomy.zip holds the whole taxonomy:
jppfs (J-GAAP statements), jpigp (IFRS), jpcrp (annual securities report disclosures), jpdei, jpsps (specified securities),
jptoo/jplvh (tender offers, large holdings) with Japanese and English label, reference and presentation linkbases, plus
sample instances and entry points. Saved raw as out_dir/EDINET_taxonomy_<release-date>.zip.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest releases (each about 6 MB)
  limit=None -> every release in RELEASES (resumable: existing zips are skipped)
"""

from pathlib import Path

from ofd import http

URL = "https://www.fsa.go.jp/search/%s/1c_Taxonomy.zip"
# Release page dates found on fsa.go.jp (the taxonomy edition is named for the November that follows: 20251111 = 2026 edition)
RELEASES = ["20251111", "20241112", "20221108", "20211109", "20210806", "20201110", "20191101", "20190228", "20180228"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for rel in RELEASES[: limit if limit else None]:
        dest = out_dir / ("EDINET_taxonomy_%s.zip" % rel)
        try:
            if not dest.exists():
                nbytes += http.download(URL % rel, dest, retries=2)["bytes"]
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d release zips, %d bytes downloaded this run" % (len(files), nbytes)}

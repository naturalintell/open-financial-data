"""Fetch aiddata-chinese-lending-datasets: AidData's China/India official-finance dataset zips.

Datasets (each a zip holding an xlsx/csv plus methodology and field-definition PDFs), all keyless at docs.aiddata.org:
  How China Lends v2 (contract text coding of 100 loan contracts), How China Collateralizes, China as Lender of Last
  Resort (rescue lending), CPORTS v2 (ports finance), Seaport Finance 2000-2021, Indian Development Finance v1,
  BRI-tagged finance v1, Global Chinese Development Finance v3.0 (GCDF, ~20k projects) and the successor
  Chinese Loans and Grants to LMIC v1.0 (CLG-LMIC).

fetch(out_dir, limit=None)
  limit=N    -> sample: the N smallest zips (N=4 is under 1.5 MB) saved, and the member list of each written
                to manifest.tsv (via HTTP Range)
  limit=None -> every zip downloaded (about 80 MB) and kept as the original zip (resumable)
"""

from pathlib import Path

from ofd import http

BASE = "https://docs.aiddata.org/ad4/datasets/"
ZIPS = [  # ordered smallest first
    "WPS124_China_as_an_International_Lender_of_Last_Resort_Version_1_0_1.zip",
    "How_China_Lends_Dataset_Version_2_0.zip",
    "How_China_Collateralizes_Dataset_Version_1_0.zip",
    "Chinas_Official_Seaport_Finance_Dataset_2000_2021.zip",
    "Indian_Development_Finance_Dataset_Version_1.0.zip",
    "AidData_CPORTS_Dataset_v2.0.zip",
    "BRI_Tagged_Chinese_Official_Finance_Dataset_v1.zip",
    "AidDatas_Global_Chinese_Development_Finance_Dataset_Version_3_0.zip",
    "AidDatas_CLG_LMIC_Dataset_v1.0.zip",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    chosen = ZIPS if limit is None else ZIPS[:limit]
    files, rows, manifest = [], 0, []
    for name in chosen:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest, timeout=600)
        files.append(str(dest))
        z = http.open_remote_zip(BASE + name)
        for i in z.infolist():
            if not i.is_dir() and not i.filename.startswith("__MACOSX") and not i.filename.endswith(".DS_Store"):
                manifest.append("%s\t%s\t%d" % (name, i.filename, i.file_size))
                rows += 1
    (out_dir / "manifest.tsv").write_text("\n".join(manifest) + "\n", encoding="utf-8")
    files.append(str(out_dir / "manifest.tsv"))
    return {"files": files, "records": rows, "notes": "%d zips; records counts zip members" % len(chosen)}

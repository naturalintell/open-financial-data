"""Fetch oecd-tiva-icio: OECD Trade in Value Added (TiVA), balanced bilateral trade (BIMTS), FDI, services-trade restrictiveness.

All through the keyless OECD SDMX REST API (data as SDMX-CSV with labels), one request per dataflow:
  https://sdmx.oecd.org/sti-public/rest/data/<agency>,<dataflow>,<version>/all     (TiVA, BIMTS: served from sti-public)
  https://sdmx.oecd.org/public/rest/data/<agency>,<dataflow>,<version>/all         (FDI, STRI, export restrictions)
TiVA 2026 edition is derived from the OECD Inter-Country Input-Output (ICIO) tables; the raw ICIO matrices themselves
are zip downloads on oecd.org that refuse scripted access (HTTP 403), see the leads in source.json.

The OECD limits data downloads (documented: about 60 per hour per IP); the fetcher makes one request per dataflow and
pauses 30 s between requests in a full run. BIMTS is requested one reference year at a time (1.5 GB per year at HS6).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N data rows of 5 of the dataflows (TiVA main levels and gross exports, BIMTS 4-digit 2020, STRI, FDI flows) (the response is cut after ~N rows; the server
                streams, so only a small prefix is read)
  limit=None -> every dataflow in FLOWS in full (several GB), resumable per file (existing files skipped)
"""

import time
from pathlib import Path

from ofd import http

ACCEPT = "application/vnd.sdmx.data+csv; charset=utf-8; urn=true; file=true"
# (file stem, host, "agency,dataflow,version", query-string)
FLOWS = [
    ("tiva_mainlv", "sti-public", "OECD.STI.PIE,DSD_TIVA_MAINLV@DF_MAINLV,1.2", ""),
    ("tiva_mainsh", "sti-public", "OECD.STI.PIE,DSD_TIVA_MAINSH@DF_MAINSH,1.2", ""),
    ("tiva_exgrva", "sti-public", "OECD.STI.PIE,DSD_TIVA_EXGRVA@DF_EXGRVA,1.2", ""),
    ("tiva_imgrva", "sti-public", "OECD.STI.PIE,DSD_TIVA_IMGRVA@DF_IMGRVA,1.2", ""),
    ("tiva_fdva", "sti-public", "OECD.STI.PIE,DSD_TIVA_FDVA@DF_FDVA,1.2", ""),
    ("bimts_hs2017_4d_%d", "sti-public", "OECD.SDD.TPS,DSD_BIMTS@DF_BIMTS_HS2017_4D,1.0", "year"),
    ("bimts_hs2017_6d_%d", "sti-public", "OECD.SDD.TPS,DSD_BIMTS_6D@DF_BIMTS_HS2017_6D,1.0", "year"),
    ("stri_main", "public", "OECD.TAD.TPD,DSD_STRI@DF_STRI_MAIN,1.0", ""),
    ("stri_policy_main", "public", "OECD.TAD.TPD,DSD_STRI_POLICY@DF_STRI_POLICY_MAIN,1.0", ""),
    ("fdi_flow_ctry", "public", "OECD.DAF.INV,DSD_FDI@DF_FDI_FLOW_CTRY,1.0", ""),
    ("fdi_pos_ctry", "public", "OECD.DAF.INV,DSD_FDI@DF_FDI_POS_CTRY,1.0", ""),
    ("fdi_inc_ctry", "public", "OECD.DAF.INV,DSD_FDI@DF_FDI_INC_CTRY,1.0", ""),
    ("export_restrictions_critical_raw_materials", "public", "OECD.TAD.ADM,DSD_QDD_TAD_EXP_RESTRIC@DF_QDD_TAD_EXP_RESTRIC,1.0", ""),
]
BIMTS_YEARS = list(range(2023, 2006, -1))
ROW_BYTES = 160
SAMPLE_STEMS = ("tiva_mainlv", "tiva_exgrva", "bimts_hs2017_4d_%d", "stri_main", "fdi_flow_ctry")  # sample mode touches few flows


def _url(host, flow):
    return "https://sdmx.oecd.org/%s/rest/data/%s/all" % (host, flow)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for stem, host, flow, mode in FLOWS:
        if limit is not None and stem not in SAMPLE_STEMS:
            continue
        years = BIMTS_YEARS if mode == "year" else [None]
        if limit is not None and mode == "year":
            years = [2020]
        for year in years:
            name = (stem % year if year else stem) + ".csv"
            dest = out_dir / name
            if dest.exists() and limit is None:
                files.append(str(dest))
                continue
            params = {"startPeriod": year, "endPeriod": year} if year else None
            headers = {"Accept": ACCEPT}
            if limit is not None:
                for attempt in range(4):
                    try:
                        raw = http.get(
                            _url(host, flow), params=params, headers=headers, max_bytes=max(limit, 10) * ROW_BYTES, timeout=300
                        ).content
                        break
                    except http.FetchError as e:
                        if e.status != 429 or attempt == 3:
                            raise
                        time.sleep(45)  # hourly download quota reached
                cut = raw.rfind(b"\n")
                dest.write_bytes(raw[: cut + 1])
                records += max(0, raw[: cut + 1].count(b"\n") - 1)
                time.sleep(6)  # stay far below the OECD download quota
            else:
                ok = False
                for attempt in range(8):
                    try:
                        http.download(_url(host, flow), dest, params=params, headers=headers, timeout=1800, resume=False)
                        ok = True
                        break
                    except http.FetchError as e:
                        if e.status in (400, 404):  # dataflow or year not published
                            break
                        if e.status != 429:
                            raise
                        time.sleep(300)  # hourly download quota reached
                time.sleep(30)
                if not ok:
                    continue
            files.append(str(dest))
    return {"files": files, "records": records, "notes": "%d files; OECD allows ~60 data downloads/hour" % len(files)}

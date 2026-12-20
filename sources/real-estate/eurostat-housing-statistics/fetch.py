"""Fetch eurostat-housing-statistics: Eurostat house price indices, building permits and housing-condition indicators.

Uses the Eurostat SDMX 2.1 dissemination API, one TSV per dataset code (keyless):
  prc_hpi_q, prc_hpi_a, prc_hpi_ooq     house price index (quarterly, annual) and owner-occupied housing price index
  sts_cobp_q, sts_cobp_m, sts_cobp_a    building permits index (quarterly, monthly, annual)
  ilc_lvho01/02/05a/07a/15, ilc_mded01/03, ilc_mdho06a, ilc_lvho50a   housing cost, overcrowding, deprivation, tenure
  hbs_str_t223                          household spending on housing
  limit=N    -> sample mode: first N datasets
  limit=None -> all datasets
"""

from pathlib import Path

from ofd import http

API = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/%s"
CODES = [
    "prc_hpi_q",
    "prc_hpi_a",
    "prc_hpi_ooq",
    "sts_cobp_q",
    "sts_cobp_m",
    "sts_cobp_a",
    "ilc_lvho01",
    "ilc_lvho02",
    "ilc_lvho05a",
    "ilc_lvho07a",
    "ilc_lvho15",
    "ilc_lvho50a",
    "ilc_mded01",
    "ilc_mded03",
    "ilc_mdho06a",
    "hbs_str_t223",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for code in CODES[: limit if limit else None]:
        dest = out_dir / (code + ".tsv")
        if not dest.exists():
            http.download(API % code, dest, params={"format": "TSV", "compressed": "false"}, timeout=300)
        files.append(str(dest))
        with open(dest, "rb") as fh:
            rows += sum(1 for _ in fh) - 1
    return {"files": files, "records": rows, "notes": "one TSV per Eurostat dataset code"}

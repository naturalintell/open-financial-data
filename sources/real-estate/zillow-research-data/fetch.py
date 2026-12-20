"""Fetch zillow-research-data: Zillow Research public CSVs (ZHVI, ZORI, inventory, sales, market heat...).

The research page (zillow.com/research/data) sits behind a bot challenge, but the CSV files it links to are
served from files.zillowstatic.com without one. The page's download menu is a fixed grid of
metric x geography x housing-type files, so the file list is generated here and each candidate is
probed with a 1-byte ranged GET; combinations that do not exist (404) are skipped.

  limit=N    -> sample mode: first N existing files (national/metro first), each capped at 1 MB
  limit=None -> every existing file in full (resumable: existing files are skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://files.zillowstatic.com/research/public_csvs"
GEOS = ["Metro", "State", "County", "City", "Zip", "Neighborhood"]
SFC = "uc_sfrcondo"
TIER = "tier_0.33_0.67_sm_sa_month"
# (folder, filename pattern with {g} = geography)
METRICS = [
    ("zhvi", "{g}_zhvi_%s_%s.csv" % (SFC, TIER)),
    ("zhvi", "{g}_zhvi_%s_tier_0.0_0.33_sm_sa_month.csv" % SFC),
    ("zhvi", "{g}_zhvi_%s_tier_0.67_1.0_sm_sa_month.csv" % SFC),
    ("zhvi", "{g}_zhvi_bdrmcnt_1_%s_%s.csv" % (SFC, TIER)),
    ("zhvi", "{g}_zhvi_bdrmcnt_2_%s_%s.csv" % (SFC, TIER)),
    ("zhvi", "{g}_zhvi_bdrmcnt_3_%s_%s.csv" % (SFC, TIER)),
    ("zhvi", "{g}_zhvi_bdrmcnt_4_%s_%s.csv" % (SFC, TIER)),
    ("zhvi", "{g}_zhvi_bdrmcnt_5_%s_%s.csv" % (SFC, TIER)),
    ("zhvi", "{g}_zhvi_uc_sfr_%s.csv" % TIER),
    ("zhvi", "{g}_zhvi_uc_condo_%s.csv" % TIER),
    ("zori", "{g}_zori_uc_sfrcondomfr_sm_month.csv"),
    ("zori", "{g}_zori_uc_sfr_sm_month.csv"),
    ("zori", "{g}_zori_uc_mfr_sm_month.csv"),
    ("zhvf_growth", "{g}_zhvf_growth_%s_month.csv" % ("uc_sfrcondo_tier_0.33_0.67")),
    ("zordi", "{g}_zordi_uc_sfrcondomfr_month.csv"),
    ("invt_fs", "{g}_invt_fs_%s_sm_month.csv" % SFC),
    ("new_listings", "{g}_new_listings_%s_sm_month.csv" % SFC),
    ("sales_count_now", "{g}_sales_count_now_%s_month.csv" % SFC),
    ("median_sale_price", "{g}_median_sale_price_%s_week.csv" % SFC),
    ("median_sale_price", "{g}_median_sale_price_%s_month.csv" % SFC),
    ("median_sale_to_list", "{g}_median_sale_to_list_ratio_%s_sm_month.csv" % SFC),
    ("mean_doz_pending", "{g}_mean_doz_pending_%s_sm_month.csv" % SFC),
    ("perc_listings_price_cut", "{g}_perc_listings_price_cut_%s_sm_month.csv" % SFC),
    ("pct_sold_above_list", "{g}_pct_sold_above_list_%s_sm_month.csv" % SFC),
    ("new_con_sales_count_raw", "{g}_new_con_sales_count_raw_%s_month.csv" % SFC),
    ("market_temp_index", "{g}_market_temp_index_%s_month.csv" % SFC),
    ("new_homeowner_income_needed", "{g}_new_homeowner_income_needed_downpayment_0.20_%s_tier_0.33_0.67_sm_sa_month.csv" % SFC),
    ("total_transaction_value", "{g}_total_transaction_value_%s_sm_month.csv" % SFC),
]


def candidates():
    for geo in GEOS:  # smaller geographies last so samples are cheap
        for folder, pat in METRICS:
            yield "%s/%s" % (folder, pat.format(g=geo))


def _exists(rel):
    try:
        http.get("%s/%s" % (BASE, rel), max_bytes=1, retries=0)
        return True
    except http.FetchError as e:
        if e.status in (403, 404):
            return False
        raise


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes, missing = [], 0, 0
    for rel in candidates():
        if limit is not None and len(files) >= limit:
            break
        dest = out_dir / rel.replace("/", "__")
        if not dest.exists():
            if not _exists(rel):
                missing += 1
                continue
            http.download("%s/%s" % (BASE, rel), dest, max_bytes=1_000_000 if limit is not None else None)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %d bytes; %d candidate URLs absent" % (len(files), nbytes, missing)}

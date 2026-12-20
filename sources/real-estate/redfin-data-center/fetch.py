"""Fetch redfin-data-center: Redfin's downloadable housing market datasets.

The Data Center downloads page (redfin.com/news/data-center/downloads/) embeds the relative path of every
CSV in its JavaScript (housing_market, price_drops, delistings_relistings, contract_cancellations,
property_types, investors, luxury ... at monthly/weekly frequency and country/metro/state/county/city/zip/
neighborhood level). Files live in the public bucket
https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_data_center/<path>.
(The older redfin_market_tracker/*.tsv000.gz files now return 403.)

  limit=N    -> sample mode: first N files (smallest geographies first), each capped at 1 MB
  limit=None -> every CSV listed on the page (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.redfin.com/news/data-center/downloads/"
S3 = "https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_data_center"
# Snapshot of the paths listed on the page (Dec 2026); used when the page serves a bot challenge.
KNOWN = [
    "all_cash_loan_types/all_metros.csv",
    "all_cash_loan_types/country.csv",
    "buyers_and_sellers/monthly/all_census_regions.csv",
    "buyers_and_sellers/monthly/country.csv",
    "buyers_and_sellers/monthly/top_50_metros.csv",
    "contract_cancellations/monthly/all_cities.csv",
    "contract_cancellations/monthly/all_counties.csv",
    "contract_cancellations/monthly/all_metros.csv",
    "contract_cancellations/monthly/all_neighborhoods.csv",
    "contract_cancellations/monthly/all_states.csv",
    "contract_cancellations/monthly/all_zips.csv",
    "contract_cancellations/monthly/counties_in_top_50_metros.csv",
    "contract_cancellations/monthly/country.csv",
    "contract_cancellations/monthly/nbhds_in_top_50_metros.csv",
    "contract_cancellations/monthly/top_50_cities.csv",
    "contract_cancellations/monthly/top_50_metros.csv",
    "contract_cancellations/monthly/zips_in_top_50_metros.csv",
    "contract_cancellations/weekly/all_metros.csv",
    "contract_cancellations/weekly/country.csv",
    "contract_cancellations/weekly/top_50_metros.csv",
    "delistings_relistings/monthly/all_cities.csv",
    "delistings_relistings/monthly/all_counties.csv",
    "delistings_relistings/monthly/all_metros.csv",
    "delistings_relistings/monthly/all_neighborhoods.csv",
    "delistings_relistings/monthly/all_states.csv",
    "delistings_relistings/monthly/all_zips.csv",
    "delistings_relistings/monthly/counties_in_top_50_metros.csv",
    "delistings_relistings/monthly/country.csv",
    "delistings_relistings/monthly/nbhds_in_top_50_metros.csv",
    "delistings_relistings/monthly/top_50_cities.csv",
    "delistings_relistings/monthly/top_50_metros.csv",
    "delistings_relistings/monthly/zips_in_top_50_metros.csv",
    "delistings_relistings/weekly/all_metros.csv",
    "delistings_relistings/weekly/country.csv",
    "delistings_relistings/weekly/top_50_metros.csv",
    "ehs/monthly/all_census_regions.csv",
    "ehs/monthly/country.csv",
    "housing_affordability_tracker/all_states.csv",
    "housing_affordability_tracker/counties_in_top_100_metros.csv",
    "housing_affordability_tracker/country.csv",
    "housing_affordability_tracker/top_100_metros.csv",
    "housing_market/monthly/all_cities.csv",
    "housing_market/monthly/all_counties.csv",
    "housing_market/monthly/all_metros.csv",
    "housing_market/monthly/all_neighborhoods.csv",
    "housing_market/monthly/all_states.csv",
    "housing_market/monthly/all_zips.csv",
    "housing_market/monthly/counties_in_top_50_metros.csv",
    "housing_market/monthly/country.csv",
    "housing_market/monthly/nbhds_in_top_50_metros.csv",
    "housing_market/monthly/top_50_cities.csv",
    "housing_market/monthly/top_50_metros.csv",
    "housing_market/monthly/zips_in_top_50_metros.csv",
    "housing_market/weekly/all_metros.csv",
    "housing_market/weekly/country.csv",
    "housing_market/weekly/top_50_metros.csv",
    "investors/by_category/price_tier.csv",
    "investors/by_category/property_type.csv",
    "investors/by_metro/all_metros.csv",
    "investors/by_metro/country.csv",
    "luxury/both/all_metros.csv",
    "luxury/both/country.csv",
    "luxury/both/state.csv",
    "luxury/luxury/all_metros.csv",
    "luxury/luxury/country.csv",
    "luxury/luxury/state.csv",
    "luxury/non_luxury/all_metros.csv",
    "luxury/non_luxury/country.csv",
    "luxury/non_luxury/state.csv",
    "migration_traffic/aggregated/all_metros.csv",
    "migration_traffic/aggregated/all_states.csv",
    "migration_traffic/aggregated/national.csv",
    "migration_traffic/od_pairs/all_metros.csv",
    "migration_traffic/od_pairs/all_states.csv",
    "price_drops/monthly/all_cities.csv",
    "price_drops/monthly/all_counties.csv",
    "price_drops/monthly/all_metros.csv",
    "price_drops/monthly/all_neighborhoods.csv",
    "price_drops/monthly/all_states.csv",
    "price_drops/monthly/all_zips.csv",
    "price_drops/monthly/counties_in_top_50_metros.csv",
    "price_drops/monthly/country.csv",
    "price_drops/monthly/nbhds_in_top_50_metros.csv",
    "price_drops/monthly/top_50_cities.csv",
    "price_drops/monthly/top_50_metros.csv",
    "price_drops/monthly/zips_in_top_50_metros.csv",
    "price_drops/weekly/all_metros.csv",
    "price_drops/weekly/country.csv",
    "price_drops/weekly/top_50_metros.csv",
    "property_types/monthly/all_cities.csv",
    "property_types/monthly/all_counties.csv",
    "property_types/monthly/all_metros.csv",
    "property_types/monthly/all_neighborhoods.csv",
    "property_types/monthly/all_states.csv",
    "property_types/monthly/all_zips.csv",
    "property_types/monthly/counties_in_top_50_metros.csv",
    "property_types/monthly/country.csv",
    "property_types/monthly/nbhds_in_top_50_metros.csv",
    "property_types/monthly/top_50_cities.csv",
    "property_types/monthly/top_50_metros.csv",
    "property_types/monthly/zips_in_top_50_metros.csv",
    "rhpi/monthly/all_metros.csv",
    "rhpi/monthly/country.csv",
    "starter_homes/all_metros.csv",
    "starter_homes/country.csv",
    "starter_homes/state.csv",
]
ORDER = ["country", "state", "metro", "county", "city", "zip", "neighborhood"]


def paths():
    found = set(KNOWN)
    try:  # pick up newly added files if the page is reachable; never try to get around a challenge
        html = http.get_text(PAGE, retries=0)
        found |= set(re.findall(r"'([a-z_]+(?:/[a-z_0-9]+)+/?[A-Za-z0-9_]*\.csv)'", html))
    except http.FetchError:
        pass

    def rank(p):
        name = p.rsplit("/", 1)[1]
        return (next((i for i, g in enumerate(ORDER) if g in name), 9), p)

    return sorted(found, key=rank)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    plist = paths()
    if limit is not None:
        plist = plist[:limit]
    files, nbytes = [], 0
    for p in plist:
        dest = out_dir / p.replace("/", "__")
        if not dest.exists():
            http.download("%s/%s" % (S3, p), dest, max_bytes=1_000_000 if limit is not None else None)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %d bytes" % (len(files), nbytes)}

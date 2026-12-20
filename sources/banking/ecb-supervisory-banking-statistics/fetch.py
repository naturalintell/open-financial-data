"""Fetch ecb-supervisory-banking-statistics: ECB Supervisory Banking Statistics: quarterly prudential data on significant and less significant euro-area banks.

ECB Data Portal SDMX 2.1 REST API (https://data-api.ecb.europa.eu/service/data/SUP), no key.
The flow has 12 key dimensions; REF_AREA is dimension 2, so each request uses the key
"." + area + 10 dots (all frequencies and series for one reporting country) and asks for CSV
(format=csvdata), which includes the series TITLE and TITLE_COMPL descriptions.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N reporting areas that have data, at the latest observation of each series
  limit=None -> every reporting area, full history, one CSV per area (resumable: existing files skipped)
"""

from ofd.kit import sdmx

API = "https://data-api.ecb.europa.eu/service/data/SUP"
NDIMS = 12
# Fallback only. The areas are normally read from the dataflow's own series keys: besides the member states the
# flow has a large aggregate area "B01" (12,000 of 28,000 series, ~190 MB) that no country list would catch.
AREAS = [
    "AT",
    "B01",
    "BE",
    "BG",
    "CY",
    "DE",
    "EE",
    "ES",
    "FI",
    "FR",
    "GR",
    "HR",
    "IE",
    "IT",
    "LT",
    "LU",
    "LV",
    "MT",
    "NL",
    "PT",
    "SI",
    "SK",
]


def fetch(out_dir, limit=None):
    return sdmx.fetch_by_area(out_dir, limit, API, NDIMS, AREAS, "sup")

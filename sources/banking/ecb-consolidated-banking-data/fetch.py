"""Fetch ecb-consolidated-banking-data: ECB Consolidated Banking Data (CBD2): EU banking-sector balance sheet, income, asset quality and solvency indicators.

ECB Data Portal SDMX 2.1 REST API (https://data-api.ecb.europa.eu/service/data/CBD2), no key.
The flow has 16 key dimensions; REF_AREA is dimension 2, so each request uses the key
"." + area + 14 dots (all frequencies and series for one reporting country) and asks for CSV
(format=csvdata), which includes the series TITLE and TITLE_COMPL descriptions.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N reporting areas that have data, at the latest observation of each series
  limit=None -> every reporting area, full history, one CSV per area (resumable: existing files skipped)
"""

from ofd.kit import sdmx

API = "https://data-api.ecb.europa.eu/service/data/CBD2"
NDIMS = 16
# Fallback only. The areas are normally read from the dataflow's own series keys, because the flow also holds the
# aggregates B0 and U2 and GB, which a plain list of EU member states would miss.
AREAS = [
    "AT",
    "B0",
    "BE",
    "BG",
    "CY",
    "CZ",
    "DE",
    "DK",
    "EE",
    "ES",
    "FI",
    "FR",
    "GB",
    "GR",
    "HR",
    "HU",
    "IE",
    "IT",
    "LT",
    "LU",
    "LV",
    "MT",
    "NL",
    "PL",
    "PT",
    "RO",
    "SE",
    "SI",
    "SK",
    "U2",
]


def fetch(out_dir, limit=None):
    return sdmx.fetch_by_area(out_dir, limit, API, NDIMS, AREAS, "cbd2")

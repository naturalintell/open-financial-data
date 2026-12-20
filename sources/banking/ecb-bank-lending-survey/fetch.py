"""Fetch ecb-bank-lending-survey: Euro area Bank Lending Survey: quarterly credit standards and loan demand reported by national banks.

ECB Data Portal SDMX 2.1 REST API (https://data-api.ecb.europa.eu/service/data/BLS), no key.
The flow has 10 key dimensions; REF_AREA is dimension 2, so each request uses the key
"." + area + 8 dots (all frequencies and series for one reporting country) and asks for CSV
(format=csvdata), which includes the series TITLE and TITLE_COMPL descriptions.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N reporting areas that have data, at the latest observation of each series
  limit=None -> every reporting area, full history, one CSV per area (resumable: existing files skipped)
"""

from ofd.kit import sdmx

API = "https://data-api.ecb.europa.eu/service/data/BLS"
NDIMS = 10
# Fallback only: the areas are normally read from the dataflow's own series keys (euro-area members plus U2).
AREAS = ["AT", "BE", "BG", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PT", "SI", "SK", "U2"]


def fetch(out_dir, limit=None):
    return sdmx.fetch_by_area(out_dir, limit, API, NDIMS, AREAS, "bls")

"""Fetch canada-open-government-ckan-finance: finance-related dataset metadata from the Open Government Canada CKAN catalogue.

One record = one catalogue entry (title, description, publisher, tags, licence, resource formats and URLs)
for a dataset matching one of the finance search terms. This is a catalogue crawl: the records are
metadata that tell a later session which underlying datasets to fetch.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N records in total, spread over the first search terms
  limit=None -> every hit (up to the CKAN 10,000-row paging window) for every search term, de-duplicated by id
"""

from ofd.kit import ckan

BASE = "https://open.canada.ca/data"
TERMS = [
    "bank",
    "banking",
    "finance",
    "financial",
    "budget",
    "tax",
    "taxation",
    "insurance",
    "securities",
    "stock exchange",
    "investment",
    "loan",
    "credit",
    "mortgage",
    "debt",
    "bond",
    "pension",
    "fund",
    "expenditure",
    "revenue",
    "spending",
    "grants",
    "subsidy",
    "company register",
    "exchange rate",
    "interest rate",
    "inflation",
    "gdp",
    "economic",
    "procurement",
]


def fetch(out_dir, limit=None):
    return ckan.crawl_catalogue(out_dir, limit, BASE, TERMS)

"""Fetch uk-insolvency-service-publications: Insolvency Service publications on GOV.UK.

Source: GOV.UK Search API (listing) + GOV.UK Content API (full document JSON), both keyless.
  limit=N    -> sample mode: newest N documents
  limit=None -> every matching document, one JSONL file per publication year (resumable)
"""

from ofd.kit import govuk

FILTERS = {"filter_organisations": "insolvency-service"}  # search filters: organisation and/or format
START_YEAR = 2000


def fetch(out_dir, limit=None):
    return govuk.fetch_by_year(out_dir, limit, FILTERS, START_YEAR)

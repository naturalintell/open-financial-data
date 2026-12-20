"""Fetch ecb-bond-yields-and-systemic-stress-indicators: ECB Data Portal (SDMX 2.1 REST, keyless) bond yield and stress flows.

  IRS   long-term interest rate statistics: 10-year government bond yields for convergence purposes (Maastricht),
        EU and euro-area members, monthly from 1993
  CISS  Composite Indicator of Systemic Stress (euro area, US, UK and sub-indices for bond, equity, money, FX and
        financial-intermediary markets), daily and weekly, from 1999
  FM    financial market data: daily benchmark yields, equity indices, exchange rates and commodity prices
Endpoint: https://data-api.ecb.europa.eu/service/data/<flow>?format=csvdata   (one unfiltered request per flow)

fetch(out_dir, limit=None)
  limit=N    -> sample: each flow is read through the same request but the body is cut after about N KB
                (at a line boundary)
  limit=None -> each flow in full (about 125 MB in total), one CSV per flow, existing files skipped
"""

from ofd.kit import sdmx

API = "https://data-api.ecb.europa.eu/service/data/"
FLOWS = ["IRS", "CISS", "FM"]


def fetch(out_dir, limit=None):
    return sdmx.fetch_flows(out_dir, limit, API, FLOWS)

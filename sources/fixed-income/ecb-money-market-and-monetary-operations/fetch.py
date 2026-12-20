"""Fetch ecb-money-market-and-monetary-operations: ECB Data Portal (SDMX 2.1 REST, keyless) money market flows.

  EST   euro short-term rate (EUR STR) and compounded rate indices/averages, daily since 2019-10
  EON   EONIA overnight rate (discontinued Jan 2022), daily since 1999
  MMSR  Money Market Statistical Reporting aggregates (volumes and rates of unsecured, secured/repo, FX swap and
        OIS segments by maturity and counterparty sector), daily
  MMS   Money market statistics (euro-area MFI money market volumes by instrument)
  OMO   Open market operations (ECB tenders: MRO, LTRO, TLTRO allotments, rates, bids)
Endpoint: https://data-api.ecb.europa.eu/service/data/<flow>?format=csvdata   (one unfiltered request per flow)

fetch(out_dir, limit=None)
  limit=N    -> sample: each flow is read through the same request but the body is cut after about N KB
                (at a line boundary)
  limit=None -> each flow in full (about 35 MB in total), one CSV per flow, existing files skipped
"""

from ofd.kit import sdmx

API = "https://data-api.ecb.europa.eu/service/data/"
FLOWS = ["EST", "EON", "MMSR", "MMS", "OMO"]


def fetch(out_dir, limit=None):
    return sdmx.fetch_flows(out_dir, limit, API, FLOWS)

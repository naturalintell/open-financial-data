"""open-financial-data: a directory of public financial data sources, each with a tested fetcher.

    from ofd import catalog, harness

    catalog.source_ids()                         # every source id
    catalog.load_source("fomc-documents")        # one record
    harness.run("fomc-documents", "out", 5)      # fetch a sample

Fetchers use ``ofd.http`` (polite, resumable HTTP), ``ofd.config`` (keys from
``.env``) and the shared helpers in ``ofd.kit``.
"""

__version__ = "0.1.0"

"""Shared building blocks for fetchers that talk to the same kind of publisher.

One module per platform or publisher family. A fetcher keeps what is particular
to its source (URLs, form types, filters) and calls the kit for the rest:

    from ofd.kit import edgar

Each module keeps parsing (pure functions, unit-tested in ``tests/``) apart
from network calls (which go through ``ofd.http``).
"""

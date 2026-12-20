"""Paths, ``.env`` loading and the ``NeedsSetup`` signal that fetchers raise."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

PACKAGE_PARENT = Path(__file__).resolve().parent.parent  # src/, the directory to put on sys.path
# The repository checkout. OFD_ROOT points the tools at another one (an installed package, a test fixture).
ROOT = Path(os.environ.get("OFD_ROOT") or PACKAGE_PARENT.parent).resolve()
SOURCES = ROOT / "sources"
CATALOG = ROOT / "catalog"
VIEWER = ROOT / "viewer"
TAXONOMY = ROOT / "taxonomy.json"
COLLECTIONS = ROOT / "collections.json"
DATA = ROOT / "data"  # full downloads: ./ofd fetch <id>
SAMPLES = ROOT / ".samples"  # live-test samples: ./ofd test <id>
CACHE = ROOT / ".cache"  # throttle locks

PROJECT_URL = "https://github.com/naturalintell/open-financial-data"
SITE_URL = "https://natural.inc/open-financial-data"  # where the maintainers host the viewer

_env_loaded = False


class NeedsSetup(Exception):
    """A fetcher needs something only a person can provide: an API key, a registration.

    The test harness records this as status ``needs_setup`` instead of ``failed``,
    and the message tells the person exactly what to do.
    """

    def __init__(self, var: str, how: str = ""):
        self.var = var
        self.how = how
        super().__init__("%s is not set. %s" % (var, how))


def _env_value(raw: str) -> str:
    """The value of one ``.env`` line: a quoted value keeps everything inside the quotes (``#`` too);
    an unquoted one ends at `` #`` (a trailing comment)."""
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    return re.split(r"\s+#", raw, maxsplit=1)[0].strip()


def parse_env(text: str) -> dict:
    """Parse ``KEY=VALUE`` lines. Blank lines, comments and empty values are skipped.

    A leading UTF-8 BOM and ``export `` before the key are accepted, quotes around a value are removed
    and an unquoted value may be followed by `` # comment``.
    """
    out = {}
    for line in text.lstrip("\ufeff").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("export") and key[6:7].isspace():
            key = key[6:].strip()
        value = _env_value(value)
        if value and key:
            out[key] = value
    return out


def load_env() -> None:
    """Load ``ROOT/.env`` into ``os.environ`` once. A real, non-empty environment variable wins over ``.env``."""
    global _env_loaded
    if _env_loaded:
        return
    _env_loaded = True
    env = ROOT / ".env"
    if env.exists():
        for key, value in parse_env(env.read_text(encoding="utf-8-sig")).items():
            if not os.environ.get(key, "").strip():
                os.environ[key] = value


def get(name: str, default: Optional[str] = None) -> Optional[str]:
    """An environment variable (or ``.env`` entry), or ``default`` when unset or empty."""
    load_env()
    return os.environ.get(name, "").strip() or default


def require(name: str, how: str = "") -> str:
    """Return an environment variable, or raise ``NeedsSetup`` with instructions for a person."""
    value = get(name)
    if not value:
        raise NeedsSetup(name, how)
    return value

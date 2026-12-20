"""``python -m ofd`` is the same as ``./ofd``."""

import sys

from .cli import main

sys.exit(main())

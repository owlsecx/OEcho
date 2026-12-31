from __future__ import annotations

import logging

logging.basicConfig(
    level   = logging.WARNING,
    format  = "%(asctime)s  %(levelname)s  %(message)s",
    datefmt = "%H:%M:%S",
)

log = logging.getLogger("oecho")

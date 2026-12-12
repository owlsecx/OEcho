from __future__ import annotations

import os
import platform
from pathlib import Path

TOOL        = "OEcho"


VERSION     = "v1.0"


DEV         = "khaled.s.haddad"


SITE        = "owlsec.org"


YEAR        = "2026"


REPORT_DIR  = Path("oecho_reports")


IS_WINDOWS  = platform.system() == "Windows"


IS_LINUX    = platform.system() == "Linux"


IS_ROOT     = (os.geteuid() == 0) if hasattr(os, "geteuid") else False


DEFAULT_THR    = 150


MAX_THR        = 512


DEFAULT_TOUT   = 1000   # ms


DEFAULT_RETRIES= 1


MAX_PACKETS    = 50


ENABLE_TCP_FALLBACK = True


TTL_OS = {
    (64,  64):  "Linux / Android / macOS",
    (128, 128): "Windows",
    (255, 255): "Cisco / BSD / Solaris",
}

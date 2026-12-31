from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import time
from typing import Optional, Tuple

from .colour_design_system import _dbg
from .identity_constants import IS_LINUX, IS_ROOT, IS_WINDOWS
from .ttl_os_heuristic import _parse_ttl

def _sub_ping(ip: str, timeout_ms: int = 1000,
              count: int = 1) -> Tuple[bool, Optional[float], Optional[int]]:
    """
    Subprocess-based ping.
    Returns (alive, rtt_ms, ttl).
    """
    if IS_WINDOWS:
        cmd         = ["ping", "-n", str(count), "-w", str(timeout_ms), ip]
        success_str = "Reply from"
    else:
        cmd         = ["ping", "-n", "-c", str(count), "-W", f"{timeout_ms / 1000:g}", ip]
        success_str = "bytes from"

    try:
        res = subprocess.run(
            cmd,
            stdout  = subprocess.PIPE,
            stderr  = subprocess.PIPE,
            timeout = (timeout_ms / 1000 + 1) * count + 2,
            env     = {**os.environ, "LC_ALL": "C"},
        )
    except FileNotFoundError:
        raise RuntimeError("The 'ping' command is not installed — install iputils-ping or run as root.")
    except subprocess.TimeoutExpired:
        return False, None, None

    text = res.stdout.decode("cp850" if IS_WINDOWS else "utf-8", errors="ignore")
    if success_str not in text:
        return False, None, None
    rtt = re.search(r"time[=<]\s*([\d.]+)", text)
    return True, float(rtt.group(1)) if rtt else None, _parse_ttl(text)


def _arp_ping(ip: str, timeout_s: float = 1.0) -> Tuple[bool, Optional[float]]:
    """
    ARP-based host discovery for local subnets (Linux + root).
    Uses arping if available, otherwise skips.
    """
    if not (IS_LINUX and IS_ROOT) or ":" in ip or not shutil.which("arping"):
        return False, None
    try:
        t0 = time.perf_counter()
        # -w is the time limit in both common arping programs
        r  = subprocess.run(
            ["arping", "-c", "1", "-w", str(max(1, math.ceil(timeout_s))), ip],
            stdout  = subprocess.PIPE,
            stderr  = subprocess.PIPE,
            timeout = timeout_s + 3,
        )
        elapsed = (time.perf_counter() - t0) * 1000
        text = r.stdout.decode("utf-8", errors="ignore")
        if re.search(r"\b1 packets received|Received 1 response", text):
            return True, round(elapsed, 2)
    except (OSError, subprocess.TimeoutExpired) as exc:
        _dbg(f"arp_ping({ip}): {exc}")
    return False, None

from __future__ import annotations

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
    t_sec = max(1, timeout_ms // 1000)

    if IS_WINDOWS:
        cmd         = ["ping", "-n", str(count), "-w", str(timeout_ms), ip]
        success_str = "Reply from"
    else:
        cmd         = ["ping", "-c", str(count), "-W", str(t_sec), ip]
        success_str = "bytes from"

    try:
        t0  = time.perf_counter()
        res = subprocess.run(
            cmd,
            stdout  = subprocess.PIPE,
            stderr  = subprocess.PIPE,
            timeout = t_sec * count + 2,
        )
        elapsed = (time.perf_counter() - t0) * 1000
        enc  = "cp850" if IS_WINDOWS else "utf-8"
        text = res.stdout.decode(enc, errors="ignore")

        if success_str not in text:
            return False, None, None

        rtt = None
        for token in text.split():
            if token.startswith("time=") or token.startswith("time<"):
                try:
                    rtt = float(
                        token.split("=")[1].split("<")[0]
                        .replace("ms", "").strip()
                    )
                except Exception:
                    pass
                break
        ttl = _parse_ttl(text)
        return True, rtt or round(elapsed, 2), ttl

    except subprocess.TimeoutExpired:
        return False, None, None
    except Exception as exc:
        _dbg(f"sub_ping({ip}): {exc}")
        return False, None, None


def _arp_ping(ip: str, timeout_s: float = 1.0) -> Tuple[bool, Optional[float]]:
    """
    ARP-based host discovery for local subnets (Linux + root).
    Uses arping if available, otherwise skips.
    """
    if not (IS_LINUX and IS_ROOT):
        return False, None
    arping = subprocess.run(
        ["which", "arping"], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    if arping.returncode != 0:
        return False, None
    try:
        t0 = time.perf_counter()
        r  = subprocess.run(
            ["arping", "-c", "1", "-W", str(timeout_s), ip],
            stdout  = subprocess.PIPE,
            stderr  = subprocess.PIPE,
            timeout = timeout_s + 1,
        )
        elapsed = (time.perf_counter() - t0) * 1000
        text = r.stdout.decode("utf-8", errors="ignore")
        if "1 packets received" in text or "Received 1" in text:
            return True, round(elapsed, 2)
    except Exception as exc:
        _dbg(f"arp_ping({ip}): {exc}")
    return False, None

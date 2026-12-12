from __future__ import annotations

import subprocess
from typing import Dict, List

from .colour_design_system import _dbg, _warn
from .identity_constants import IS_WINDOWS
from .ip_target_helpers import _rdns

def _traceroute(ip: str, max_hops: int = 30,
                timeout_ms: int = 2000) -> List[Dict]:
    """
    Simple traceroute using system command.
    Returns list of hop dicts: {hop, ip, rtt, hostname}.
    """
    hops = []
    if IS_WINDOWS:
        cmd = ["tracert", "-d", "-h", str(max_hops), "-w",
               str(timeout_ms), ip]
    else:
        cmd = ["traceroute", "-n", "-m", str(max_hops),
               "-w", str(max(1, timeout_ms // 1000)), ip]

    try:
        out = subprocess.run(
            cmd,
            stdout  = subprocess.PIPE,
            stderr  = subprocess.PIPE,
            timeout = (max_hops * timeout_ms / 1000) + 5,
        )
        text = out.stdout.decode("utf-8", errors="ignore")
        for line in text.splitlines():
            parts = line.split()
            if not parts:
                continue
            try:
                hop = int(parts[0])
            except (ValueError, IndexError):
                continue
            rtt  = None
            addr = "*"
            for p in parts[1:]:
                if p.replace(".", "").isdigit():
                    try:
                        rtt = float(p)
                    except ValueError:
                        pass
                elif p.count(".") == 3:
                    addr = p
                elif p != "*" and p != "ms":
                    try:
                        rtt = float(p)
                    except ValueError:
                        pass
            hops.append({
                "hop":      hop,
                "ip":       addr,
                "rtt":      rtt,
                "hostname": _rdns(addr) if addr != "*" else "",
            })
    except FileNotFoundError:
        _warn("traceroute / tracert not found on this system.")
    except subprocess.TimeoutExpired:
        _warn("Traceroute timed out.")
    except Exception as exc:
        _dbg(f"traceroute({ip}): {exc}")
    return hops

from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from typing import List, Optional

from .colour_design_system import _warn

def _gen_ips_cidr(cidr: str) -> List[str]:
    """Expand CIDR — supports both IPv4 and IPv6."""
    net = ipaddress.ip_network(cidr, strict=False)
    hosts = list(net.hosts())
    if not hosts:
        # /32 or /128 — single host
        hosts = [net.network_address]
    return [str(h) for h in hosts]


def _gen_ips_range(start: str, end: str) -> List[str]:
    s = int(ipaddress.IPv4Address(start))
    e = int(ipaddress.IPv4Address(end))
    if s > e:
        raise ValueError(f"Start IP ({start}) > End IP ({end}).")
    if (e - s) > 1_000_000:
        raise ValueError("Range exceeds 1,000,000 IPs — aborting for safety.")
    return [str(ipaddress.IPv4Address(i)) for i in range(s, e + 1)]


def _load_host_file(path: str) -> List[str]:
    """
    Load targets from a plain-text file.
    Accepts: IPs, CIDRs, hostnames — one per line.
    Lines starting with # are ignored.
    """
    targets = []
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {path}")
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Try CIDR
        if "/" in line:
            try:
                targets.extend(_gen_ips_cidr(line))
                continue
            except Exception:
                pass
        # Try hostname/IP
        try:
            resolved = socket.gethostbyname(line)
            targets.append(resolved)
        except Exception:
            _warn(f"Skipping unresolvable: {line}")
    return list(dict.fromkeys(targets))  # deduplicate, preserve order


def _resolve(host: str) -> Optional[str]:
    """Resolve hostname → IP; returns None on failure."""
    try:
        return socket.gethostbyname(host)
    except Exception:
        return None


def _rdns(ip: str) -> str:
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return ""

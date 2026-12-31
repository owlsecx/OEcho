from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from typing import List, Optional

from .colour_design_system import _warn

MAX_SWEEP = 1_000_000


def _gen_ips_cidr(cidr: str) -> List[str]:
    """Expand CIDR — supports both IPv4 and IPv6."""
    net = ipaddress.ip_network(cidr.strip(), strict=False)
    if net.num_addresses > MAX_SWEEP:
        raise ValueError(f"{net} has more than {MAX_SWEEP:,} addresses — use a smaller network.")
    hosts = list(net.hosts())
    if not hosts:
        # /32 or /128 — single host
        hosts = [net.network_address]
    return [str(h) for h in hosts]


def _gen_ips_range(start: str, end: str) -> List[str]:
    first, last = ipaddress.ip_address(start.strip()), ipaddress.ip_address(end.strip())
    if first.version != last.version:
        raise ValueError("Start and end must both be IPv4 or both IPv6.")
    s, e = int(first), int(last)
    if s > e:
        raise ValueError(f"Start IP ({start}) > End IP ({end}).")
    if (e - s) >= MAX_SWEEP:
        raise ValueError(f"Range exceeds {MAX_SWEEP:,} IPs — aborting for safety.")
    return [str(type(first)(i)) for i in range(s, e + 1)]


def _gen_ips_target(target: str, end: Optional[str] = None) -> List[str]:
    """Turn a --sweep value into addresses: file, CIDR, range or single host."""
    target = target.strip()
    if end:
        return _gen_ips_range(target, end)
    if Path(target).is_file():
        return _load_host_file(target)
    if "/" in target:
        return _gen_ips_cidr(target)
    first, dash, last = target.partition("-")
    if dash:
        try:
            ipaddress.ip_address(first.strip())
        except ValueError:
            pass                # a host name may contain a dash
        else:
            return _gen_ips_range(first, last)
    ip = _resolve(target)
    if ip is None:
        raise ValueError(f"Cannot resolve: {target}")
    return [ip]


def _load_host_file(path: str) -> List[str]:
    """
    Load targets from a plain-text file.
    Accepts: IPs, CIDRs, hostnames — one per line.
    Lines starting with # are ignored.
    """
    targets = []
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if "/" in line:
            try:
                targets.extend(_gen_ips_cidr(line))
            except ValueError as exc:
                _warn(f"Skipping: {exc}")
            continue
        resolved = _resolve(line)
        if resolved:
            targets.append(resolved)
        else:
            _warn(f"Skipping unresolvable: {line}")
    return list(dict.fromkeys(targets))  # deduplicate, preserve order


def _resolve(host: str) -> Optional[str]:
    """Resolve hostname → IP (IPv4 first); returns None on failure."""
    try:
        return str(ipaddress.ip_address(host.strip()))
    except ValueError:
        pass
    try:
        found = socket.getaddrinfo(host.strip(), None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return None
    found.sort(key=lambda x: x[0] != socket.AF_INET)
    return found[0][4][0] if found else None


def _rdns(ip: str) -> str:
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return ""

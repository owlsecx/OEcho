from __future__ import annotations

import ipaddress
import json
import socket
import statistics
import struct
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .banner import show_banner
from .colour_design_system import C, SEP, _ok, color, pause
from .identity_constants import DEFAULT_RETRIES, DEFAULT_TOUT, IS_ROOT, IS_WINDOWS
from .ip_target_helpers import _gen_ips_cidr
from .subprocess_ping_portable_fallback import _arp_ping, _sub_ping
from .ttl_os_heuristic import _checksum, _raw_ping, _ttl_os

def ping_host(
    ip: str,
    timeout_ms:  int  = DEFAULT_TOUT,
    retries:     int  = DEFAULT_RETRIES,
    use_raw:     bool = True,
    use_arp:     bool = True,
    use_tcp:     bool = True,
) -> Dict:
    """
    Full ping dispatcher with retry + ARP and TCP fallback.
    Returns a result dict with keys:
      ip, alive, rtt, ttl, os_hint, method, retries
    """
    timeout_s = timeout_ms / 1000
    raw       = IS_ROOT and use_raw and not IS_WINDOWS and ":" not in ip
    method    = "raw-icmp" if raw else "subprocess"

    def result(alive, rtt=None, ttl=None, how=method, tries=retries) -> Dict:
        return {
            "ip":      ip,
            "alive":   alive,
            "rtt":     rtt,
            "ttl":     ttl,
            "os_hint": _ttl_os(ttl),
            "method":  how,
            "retries": tries,
        }

    for attempt in range(max(1, retries)):
        if raw:
            alive, rtt, ttl = _raw_ping(ip, timeout_s, seq=attempt + 1)
        else:
            alive, rtt, ttl = _sub_ping(ip, timeout_ms)
        if alive:
            return result(True, rtt, ttl, tries=attempt)

    # ARP fallback for LAN
    if use_arp:
        alive, rtt = _arp_ping(ip, timeout_s)
        if alive:
            return result(True, rtt, how="arp")

    # TCP connect-ping fallback (ICMP filtered)
    if use_tcp:
        alive, rtt, _ = _tcp_ping(ip, timeout_s=timeout_s)
        if alive:
            return result(True, rtt, how="tcp")

    return result(False)


def _tcp_ping(ip: str, ports=(80, 443, 22, 53),
              timeout_s: float = 1.0) -> Tuple[bool, Optional[float], Optional[int]]:
    """TCP connect fallback when ICMP is filtered. A refused connection is an
    answer too: only a running host can refuse."""
    for port in ports:
        t0 = time.perf_counter()
        try:
            socket.create_connection((ip, port), timeout=timeout_s).close()
        except ConnectionRefusedError:
            pass
        except OSError:
            continue
        return True, round((time.perf_counter() - t0) * 1000, 2), None
    return False, None, None


def _latency_stats(rtts: List[float]) -> Dict:
    if not rtts:
        return {"count": 0}
    s = sorted(rtts)
    def pct(p):
        if not s:
            return None
        k = (len(s) - 1) * p / 100.0
        f = int(k); c = min(f + 1, len(s) - 1)
        return round(s[f] + (s[c] - s[f]) * (k - f), 2)
    return {
        "count": len(s),
        "min": round(s[0], 2),
        "max": round(s[-1], 2),
        "avg": round(statistics.mean(s), 2),
        "stdev": round(statistics.pstdev(s), 2) if len(s) > 1 else 0.0,
        "p50": pct(50),
        "p90": pct(90),
        "p99": pct(99),
    }


def _parse_excludes(raw: str) -> List:
    """Parse comma-separated IPs/CIDRs to exclude. A bad entry is an error:
    ignoring it would probe a host the user wanted left alone."""
    out = []
    for part in (raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if "/" in part:
                out.append(ipaddress.ip_network(part, strict=False))
            else:
                out.append(ipaddress.ip_address(part))
        except ValueError:
            raise ValueError(f"Bad exclude entry: {part}")
    return out


def _is_excluded(ip: str, excludes) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for ex in excludes:
        if isinstance(ex, (ipaddress.IPv4Network, ipaddress.IPv6Network)):
            if addr in ex:
                return True
        elif addr == ex:
            return True
    return False


def action_sandbox(wait: bool = True):
    show_banner("Offline Sandbox")
    print(color("  ┌─ OFFLINE SANDBOX SELF-TEST", C.YELLOW + C.BOLD))
    print()
    n = 0
    ips = _gen_ips_cidr("127.0.0.0/30")
    assert len(ips) == 2  # .hosts() usable addresses
    ips32 = _gen_ips_cidr("127.0.0.1/32")
    assert ips32 == ["127.0.0.1"]
    _ok(f"CIDR expand /30 → {len(ips)} hosts, /32 → {ips32}"); n += 1
    ex = _parse_excludes("127.0.0.1,10.0.0.0/8")
    assert _is_excluded("127.0.0.1", ex) and _is_excluded("10.1.2.3", ex)
    assert not _is_excluded("8.8.8.8", ex)
    _ok("Exclude parser OK"); n += 1
    st = _latency_stats([1.0, 2.0, 3.0, 10.0, 4.0])
    assert st["p50"] == 3.0 and st["avg"] == 4.0
    _ok(f"Latency stats: avg={st['avg']} p50={st['p50']} p90={st['p90']}"); n += 1
    packet = struct.pack("!BBHHH", 8, 0, 0, 1, 1)
    packet = struct.pack("!BBHHH", 8, 0, _checksum(packet), 1, 1)
    assert _checksum(packet) == 0       # a valid ICMP packet sums to zero
    _ok("ICMP checksum OK"); n += 1
    hint = _ttl_os(64)
    assert hint
    _ok(f"TTL OS hint for 64: {hint}"); n += 1
    print(); print(SEP)
    _ok(f"Sandbox passed ({n}/5). No network used.")
    print(SEP)
    if wait:
        pause()


def _save_jsonl(results: List[Dict], path: Path):
    with path.open("w", encoding="utf-8") as fh:
        for row in results:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    _ok(f"JSONL report → {path}")

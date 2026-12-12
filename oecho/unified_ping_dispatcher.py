from __future__ import annotations

import ipaddress
import json
import socket
import statistics
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .banner import show_banner
from .colour_design_system import C, SEP, _ok, _warn, color, pause
from . import identity_constants
from .identity_constants import DEFAULT_RETRIES, DEFAULT_TOUT, IS_LINUX, IS_ROOT, IS_WINDOWS
from .ip_target_helpers import _gen_ips_cidr
from .subprocess_ping_portable_fallback import _arp_ping, _sub_ping
from .ttl_os_heuristic import _raw_ping, _ttl_os

def ping_host(
    ip: str,
    timeout_ms:  int  = DEFAULT_TOUT,
    retries:     int  = DEFAULT_RETRIES,
    use_raw:     bool = True,
    use_arp:     bool = True,
) -> Dict:
    """
    Full ping dispatcher with retry + ARP fallback.
    Returns a result dict with keys:
      ip, alive, rtt, ttl, os_hint, method
    """
    timeout_s = timeout_ms / 1000

    for attempt in range(max(1, retries)):
        if IS_ROOT and use_raw and not IS_WINDOWS:
            alive, rtt, ttl = _raw_ping(ip, timeout_s, seq=attempt + 1)
            method = "raw-icmp"
        else:
            alive, rtt, ttl = _sub_ping(ip, timeout_ms)
            method = "subprocess"

        if alive:
            os_hint = _ttl_os(ttl)
            return {
                "ip":       ip,
                "alive":    True,
                "rtt":      rtt,
                "ttl":      ttl,
                "os_hint":  os_hint,
                "method":   method,
                "retries":  attempt,
            }

    # ARP fallback for LAN
    if use_arp and IS_LINUX:
        alive_arp, rtt_arp = _arp_ping(ip, timeout_s)
        if alive_arp:
            return {
                "ip":      ip,
                "alive":   True,
                "rtt":     rtt_arp,
                "ttl":     None,
                "os_hint": "",
                "method":  "arp",
                "retries": retries,
            }

    # TCP connect-ping fallback (ICMP filtered)
    if identity_constants.ENABLE_TCP_FALLBACK:
        alive_tcp, rtt_tcp, _ = _tcp_ping(ip, timeout_s=timeout_s)
    else:
        alive_tcp, rtt_tcp = False, None
    if alive_tcp:
        return {
            "ip":      ip,
            "alive":   True,
            "rtt":     rtt_tcp,
            "ttl":     None,
            "os_hint": "",
            "method":  "tcp",
            "retries": retries,
        }

    return {
        "ip":      ip,
        "alive":   False,
        "rtt":     None,
        "ttl":     None,
        "os_hint": "",
        "method":  method,
        "retries": retries,
    }


def _tcp_ping(ip: str, ports=(80, 443, 22, 53),
              timeout_s: float = 1.0) -> Tuple[bool, Optional[float], Optional[int]]:
    """TCP connect fallback when ICMP is blocked/filtered."""
    best = None
    for port in ports:
        try:
            t0 = time.perf_counter()
            with socket.create_connection((ip, port), timeout=timeout_s):
                rtt = (time.perf_counter() - t0) * 1000
            if best is None or rtt < best:
                best = rtt
        except Exception:
            continue
    if best is not None:
        return True, round(best, 2), None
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
    """Parse comma-separated IPs/CIDRs to exclude."""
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
            _warn(f"Bad exclude entry ignored: {part}")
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


def action_sandbox():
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
    assert st["p50"] is not None and st["avg"] > 0
    _ok(f"Latency stats: avg={st['avg']} p50={st['p50']} p90={st['p90']}"); n += 1
    alive, rtt, _ = _tcp_ping("127.0.0.1", ports=(1,), timeout_s=0.05)
    # port 1 almost certainly closed — function must not crash
    _ok(f"TCP ping callable (alive={alive})"); n += 1
    hint = _ttl_os(64)
    assert hint
    _ok(f"TTL OS hint for 64: {hint}"); n += 1
    print(); print(SEP)
    _ok(f"Sandbox passed ({n}/5). No external network used.")
    print(SEP)
    pause()


def _save_jsonl(results: List[Dict], path: Path):
    with path.open("w", encoding="utf-8") as fh:
        for row in results:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    _ok(f"Saved → {path}")

from __future__ import annotations

import statistics
import time

from .banner import show_banner
from .colour_design_system import C, SEP, _err, _hit, _info, color, pause
from .identity_constants import MAX_PACKETS
from .input_helpers import _ask, _confirm
from .ip_target_helpers import _rdns, _resolve
from .traceroute_offer import _run_traceroute_display
from .unified_ping_dispatcher import ping_host

def action_single():
    show_banner("Single Host Ping")

    ip_raw = _ask("Target IP or hostname")
    if not ip_raw:
        _err("No target."); pause(); return

    ip = _resolve(ip_raw)
    if ip is None:
        _err(f"Cannot resolve: {ip_raw}"); pause(); return
    if ip != ip_raw:
        _info(f"Resolved {color(ip_raw, C.WHITE)} → {color(ip, C.GREEN)}")

    try:
        count      = int(_ask("Packets to send", "4"))
        count      = max(1, min(count, MAX_PACKETS))
        timeout_ms = int(_ask("Timeout (ms)", "2000"))
        timeout_ms = max(50, min(timeout_ms, 15_000))
        interval   = float(_ask("Interval (s)", "1.0"))
        interval   = max(0.1, min(interval, 60.0))
    except ValueError:
        _err("Invalid input."); pause(); return

    print()
    print(color("  ┌─ PING RESULTS", C.YELLOW + C.BOLD))
    print()

    rtts    = []
    os_hint = ""
    success = 0
    jitters = []

    for i in range(1, count + 1):
        res = ping_host(ip, timeout_ms=timeout_ms, use_arp=False)
        seq_s = color(f"[{i:>2}/{count}]", C.DIM)

        if res["alive"]:
            success += 1
            rtt = res["rtt"] or 0.0
            os_hint = res["os_hint"] or os_hint
            rtt_s = color(f"{rtt:.2f}ms", C.YELLOW)
            ttl_s = color(f"TTL={res['ttl']}", C.DIM) if res.get("ttl") else ""
            os_s  = color(f"  [{res['os_hint']}]", C.MAGENTA) if res.get("os_hint") else ""
            if rtts:
                jitter = abs(rtt - rtts[-1])
                jitters.append(jitter)
                jit_s = color(f"  jitter={jitter:.2f}ms", C.DIM)
            else:
                jit_s = ""
            rtts.append(rtt)
            print(f"  {seq_s}  {color('●', C.GREEN)}  {rtt_s}  {ttl_s}{os_s}{jit_s}")
        else:
            print(f"  {seq_s}  {color('○', C.RED)}  {color('Request timeout', C.DIM)}")

        if i < count:
            time.sleep(interval)

    # ── Stats ─────────────────────────────────────────────────
    print()
    print(SEP)
    loss = (count - success) / count * 100
    _hit("Target",    ip,         C.WHITE)
    _hit("Sent",      count)
    _hit("Received",  success,    C.GREEN)
    _hit("Lost",
         f"{count - success} ({loss:.0f}%)",
         C.RED if loss > 0 else C.GREEN)

    if rtts:
        _hit("Min RTT",    f"{min(rtts):.2f}ms",                        C.CYAN)
        _hit("Max RTT",    f"{max(rtts):.2f}ms",                        C.CYAN)
        _hit("Avg RTT",    f"{statistics.mean(rtts):.2f}ms",            C.CYAN)
        _hit("Std Dev",    f"{statistics.stdev(rtts):.2f}ms" if len(rtts) > 1 else "—", C.DIM)
        if jitters:
            _hit("Avg Jitter", f"{statistics.mean(jitters):.2f}ms",     C.DIM)

    hn = _rdns(ip)
    if hn:
        _hit("Hostname", hn, C.DIM)

    # OS hint
    if os_hint:
        _hit("OS (heuristic)", os_hint, C.MAGENTA)

    print(SEP)

    # ── Traceroute offer ──────────────────────────────────────
    if _confirm("Run traceroute to target?", default=False):
        _run_traceroute_display(ip)

    pause()

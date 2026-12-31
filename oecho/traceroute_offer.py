from __future__ import annotations

import socket
import statistics
import subprocess
import time
from datetime import datetime
from pathlib import Path

from .banner import show_banner
from .colour_design_system import C, SEP, _err, _hit, _info, _ok, _pad, _warn, color, pause
from .identity_constants import IS_LINUX
from .input_helpers import _ask
from .ip_target_helpers import _resolve
from .traceroute import _traceroute
from .unified_ping_dispatcher import ping_host

def action_monitor():
    show_banner("Continuous Host Monitor")

    ip_raw = _ask("Target IP or hostname")
    if not ip_raw:
        _err("No target."); pause(); return

    ip = _resolve(ip_raw)
    if ip is None:
        _err(f"Cannot resolve: {ip_raw}"); pause(); return
    if ip != ip_raw:
        _info(f"Resolved {color(ip_raw, C.WHITE)} → {color(ip, C.GREEN)}")

    try:
        interval   = int(_ask("Interval (s)", "5"))
        interval   = max(1, min(interval, 300))
        timeout_ms = int(_ask("Timeout (ms)", "2000"))
        timeout_ms = max(50, min(timeout_ms, 15_000))
        alert_down = max(1, int(_ask("Alert after N consecutive failures", "3")))
    except ValueError:
        interval, timeout_ms, alert_down = 5, 2000, 3

    log_file = _ask("Log to file (leave blank to skip)", "")

    print()
    _info(
        f"Monitoring {color(ip, C.WHITE)} "
        f"every {color(str(interval)+'s', C.YELLOW)}  "
        f"{color('Ctrl+C to stop', C.DIM)}"
    )
    print(SEP)
    print()

    last_state    = None
    seq           = 0
    up_count      = 0
    dn_count      = 0
    consec_fail   = 0
    rtts          = []

    try:
        while True:
            seq += 1
            res  = ping_host(ip, timeout_ms=timeout_ms, use_arp=False)
            ts   = datetime.now().strftime("%H:%M:%S")
            alive = res["alive"]
            rtt   = res.get("rtt")

            if alive:
                up_count   += 1
                consec_fail = 0
                if rtt:
                    rtts.append(rtt)
                rtt_s   = color(f"{rtt or 0:.1f}ms", C.YELLOW)
                state_s = color("UP  ", C.GREEN + C.BOLD)
                if last_state is False:
                    _warn(f"  ↑ HOST CAME BACK UP  {ip}  [{ts}]")
            else:
                dn_count   += 1
                consec_fail += 1
                rtt_s   = color("timeout", C.DIM)
                state_s = color("DOWN", C.RED + C.BOLD)
                if last_state is True:
                    _err(f"  ↓ HOST WENT DOWN  {ip}  [{ts}]")
                if consec_fail == alert_down:
                    _err(f"  ⚠ {alert_down} consecutive failures for {ip}")

            jit_s = ""
            if len(rtts) >= 2:
                j = abs(rtts[-1] - rtts[-2])
                jit_s = color(f"  jit={j:.1f}ms", C.DIM)

            line = (
                f"  [{color(ts, C.DIM)}]"
                f"  {state_s}"
                f"  seq={color(str(seq), C.DIM)}"
                f"  {rtt_s}"
                f"  {color(f'up={up_count}', C.GREEN)}"
                f"  {color(f'dn={dn_count}', C.RED)}"
                f"{jit_s}"
            )
            print(line)

            if log_file:
                plain = (
                    f"[{ts}] {'UP' if alive else 'DOWN'}"
                    f"  seq={seq}"
                    f"  rtt={f'{rtt:.1f}ms' if rtt else 'timeout'}"
                    f"  up={up_count}  dn={dn_count}"
                )
                try:            # written at once, so a closed window loses nothing
                    with open(log_file, "a", encoding="utf-8") as fh:
                        fh.write(plain + "\n")
                except OSError as e:
                    _err(f"Could not write log: {e}")
                    log_file = ""

            last_state = alive
            time.sleep(interval)

    except KeyboardInterrupt:
        pass

    print()
    print(SEP)
    _info(
        f"Monitor stopped.  "
        f"Up: {color(str(up_count), C.GREEN)}  "
        f"Down: {color(str(dn_count), C.RED)}  "
        f"Seq: {seq}"
    )
    if rtts:
        _hit("RTT avg", f"{statistics.mean(rtts):.1f}ms", C.CYAN)
        _hit("RTT max", f"{max(rtts):.1f}ms",             C.CYAN)
    print(SEP)

    if log_file:
        _ok(f"Log saved → {log_file}")

    pause()


def _run_traceroute_display(ip: str):
    print()
    print(color("  ┌─ TRACEROUTE", C.YELLOW + C.BOLD))
    print()
    _info(f"Tracing route to {color(ip, C.WHITE)} ...")
    print()

    try:
        max_hops = int(_ask("Max hops", "30"))
        max_hops = max(1, min(max_hops, 64))
    except ValueError:
        max_hops = 30

    hops = _traceroute(ip, max_hops=max_hops)

    if not hops:
        _warn("No hop data returned.")
        return

    print(
        color(f"  {'HOP':>3}  {'IP':<18}  {'RTT':>8}  HOSTNAME", C.DIM)
    )
    print(color("  " + "─" * 54, C.DIM))

    for h in hops:
        rtt_s = f"{h['rtt']:.1f}ms" if h.get("rtt") else "*"
        hn_s  = h.get("hostname", "")[:30]
        addr  = h["ip"]
        print(
            f"  {_pad(h['hop'], 3, C.CYAN, '>')}"
            f"  {_pad(addr, 18, C.WHITE)}"
            f"  {_pad(rtt_s, 8, C.YELLOW, '>')}"
            f"  {color(hn_s, C.DIM)}"
        )

    print()
    print(SEP)


def action_traceroute():
    show_banner("Traceroute")

    ip_raw = _ask("Target IP or hostname")
    if not ip_raw:
        _err("No target."); pause(); return

    ip = _resolve(ip_raw)
    if ip is None:
        _err(f"Cannot resolve: {ip_raw}"); pause(); return
    if ip != ip_raw:
        _info(f"Resolved {color(ip_raw, C.WHITE)} → {color(ip, C.GREEN)}")

    _run_traceroute_display(ip)
    pause()


def action_interfaces():
    show_banner("Network Interfaces")
    print(color("  ┌─ LOCAL INTERFACES", C.YELLOW + C.BOLD))
    print()

    # Primary method: netifaces-free via socket / /proc/net/if_inet6
    ifaces = {}

    if IS_LINUX:
        try:
            # Read /proc/net/dev for interface names
            proc_dev = Path("/proc/net/dev")
            if proc_dev.exists():
                for line in proc_dev.read_text().splitlines()[2:]:
                    name = line.split(":")[0].strip()
                    if name:
                        ifaces[name] = {"ipv4": [], "ipv6": [], "mac": ""}
        except Exception:
            pass

        # Get IPs using `ip addr`
        try:
            out = subprocess.run(
                ["ip", "-o", "addr"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            for line in out.stdout.decode().splitlines():
                parts = line.split()
                if len(parts) < 4:
                    continue
                iface = parts[1]
                family = parts[2]
                addr   = parts[3].split("/")[0]
                if iface not in ifaces:
                    ifaces[iface] = {"ipv4": [], "ipv6": [], "mac": ""}
                if family == "inet":
                    ifaces[iface]["ipv4"].append(addr)
                elif family == "inet6":
                    ifaces[iface]["ipv6"].append(addr)
        except Exception:
            pass

        # Get MACs
        try:
            out = subprocess.run(
                ["ip", "link"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            lines = out.stdout.decode().splitlines()
            cur = None
            for line in lines:
                line = line.strip()
                if line and line[0].isdigit():
                    cur = line.split(":")[1].strip().split("@")[0]
                elif "link/ether" in line and cur:
                    mac = line.split()[1]
                    if cur in ifaces:
                        ifaces[cur]["mac"] = mac
        except Exception:
            pass

    else:
        # Fallback: hostname / socket
        try:
            hostname = socket.gethostname()
            ips = socket.gethostbyname_ex(hostname)[2]
            ifaces["default"] = {
                "ipv4": ips,
                "ipv6": [],
                "mac":  "n/a",
            }
        except Exception:
            pass

    if not ifaces:
        _warn("Could not enumerate interfaces."); pause(); return

    for name, info in ifaces.items():
        if not info["ipv4"] and not info["ipv6"]:
            continue
        print(color(f"  ◈ {name}", C.WHITE + C.BOLD))
        for ip4 in info.get("ipv4", []):
            print(f"    {_pad('IPv4', 5, C.CYAN)} {ip4}")
        for ip6 in info.get("ipv6", []):
            print(f"    {_pad('IPv6', 5, C.BLUE)} {ip6}")
        if info.get("mac"):
            print(f"    {_pad('MAC', 5, C.DIM)} {info['mac']}")
        print()

    print(SEP)
    pause()

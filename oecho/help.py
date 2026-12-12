from __future__ import annotations

from .banner import show_banner
from .colour_design_system import C, color, pause
from .identity_constants import VERSION

HELP_TEXT = f"""
  ╔══════════════════════════════════════════════════════════════╗
  ║                    OEcho {VERSION} — HELP                        ║
  ╠══════════════════════════════════════════════════════════════╣
  ║                                                              ║
  ║  ┌─ PURPOSE                                                  ║
  ║  │  OEcho discovers live hosts using ICMP / ARP.             ║
  ║  │  Designed for ORecon / Owl Security OS (Debian-based).    ║
  ║                                                              ║
  ║  ┌─ MODULES                                                  ║
  ║  │  1  Ping Sweep        — CIDR · Range · File               ║
  ║  │  2  Single Host Ping  — multi-packet + jitter stats       ║
  ║  │  3  Continuous Monitor— up/down alerts + jitter log       ║
  ║  │  4  Traceroute        — hop-by-hop path analysis          ║
  ║  │  5  Network Interfaces— local IPv4/IPv6/MAC info          ║
  ║  │  6  Offline Sandbox   — self-test (no network)            ║
  ║                                                              ║
  ║  ┌─ PING METHODS (auto-selected)                             ║
  ║  │  Raw ICMP   — Linux root, fastest, parses TTL             ║
  ║  │  Subprocess — portable fallback (ping binary)             ║
  ║  │  ARP Ping   — Linux root, LAN-only, no ICMP needed        ║
  ║                                                              ║
  ║  ┌─ OS DETECTION (heuristic via TTL)                         ║
  ║  │  TTL ≤  64  → Linux / Android / macOS                     ║
  ║  │  TTL ≤ 128  → Windows                                     ║
  ║  │  TTL ≤ 255  → Cisco / BSD / Solaris                       ║
  ║                                                              ║
  ║  ┌─ EXPORT FORMATS                                           ║
  ║  │  TXT  · JSON  · CSV  (or all three)                       ║
  ║  │  Saved to: oecho_reports/                                 ║
  ║                                                              ║
  ║  ┌─ PERMISSIONS                                              ║
  ║  │  Linux + root → raw ICMP + ARP (recommended)              ║
  ║  │  Linux (user) → subprocess ping                           ║
  ║  │  Windows      → subprocess ping (no admin needed)         ║
  ║                                                              ║
  ║  ┌─ IMPORTANT                                                ║
  ║  │  No ICMP response ≠ host offline.                         ║
  ║  │  Firewalls commonly block ICMP echo.                      ║
  ║  │  For TCP-based discovery → use ORadar.                    ║
  ║  │  AUTHORISED TESTING ONLY.                                 ║
  ║                                                              ║
  ╚══════════════════════════════════════════════════════════════╝
"""


def show_help():
    show_banner("Help")
    print(color(HELP_TEXT, C.CYAN))
    pause()

from __future__ import annotations

import sys
import time

from .banner import show_banner
from .colour_design_system import C, SEP, _pad, _warn, clear, color
from .export import action_single
from .help import show_help
from .identity_constants import DEV, SITE, TOOL
from .sweep_summary_display import action_compare, action_ipv6, action_sweep
from .unified_ping_dispatcher import action_sandbox
from .traceroute_offer import action_interfaces, action_monitor, action_traceroute

MENU_ITEMS = [
    ("1", "Ping Sweep",         "CIDR · IP range · host-list file",   action_sweep),
    ("2", "Single Host Ping",   "multi-packet ping + jitter stats",    action_single),
    ("3", "Continuous Monitor", "alert on host up/down state changes", action_monitor),
    ("4", "Traceroute",         "hop-by-hop path analysis",            action_traceroute),
    ("5", "Interfaces",         "show local network interfaces",       action_interfaces),
    ("6", "Offline Sandbox",    "self-test, no network used",          action_sandbox),
    ("7", "IPv6 Neighbours",    "every IPv6 host on the local link",   action_ipv6),
    ("8", "Compare Sweeps",     "new, gone and replaced hosts",        action_compare),
]


def main_menu():
    while True:
        show_banner()

        for key, name, desc, _ in MENU_ITEMS:
            k_c = color(f"[{key}]", C.GREEN)
            n_c = color(f"{name:<26}", C.WHITE)
            d_c = color(f"─ {desc}", C.DIM)
            print(f"  {k_c}  {n_c} {d_c}")

        print()
        print(
            f"  {color('[H]', C.YELLOW)}  {_pad('Help', 26, C.YELLOW)}"
            f" {color('[X]', C.RED)}  {color('Exit', C.RED)}"
        )
        print()
        print(SEP)

        choice = ""
        try:
            choice = input(
                color("[»] Select: ", C.CYAN)
            ).strip().upper()
        except (EOFError, KeyboardInterrupt):
            choice = "X"

        matched = False
        for key, _, _, fn in MENU_ITEMS:
            if choice == key:
                fn()
                matched = True
                break

        if not matched:
            if choice == "H":
                show_help()
            elif choice in ("X", "Q", "0", "EXIT", "QUIT"):
                clear()
                print(color(
                    f"\n  [✔] {TOOL} closed.  {DEV}  ·  {SITE}\n",
                    C.CYAN,
                ))
                sys.exit(0)
            else:
                _warn("Invalid choice.")
                time.sleep(0.5)

from __future__ import annotations

from .colour_design_system import C, SEP, clear, color
from .identity_constants import DEV, IS_ROOT, SITE, TOOL, VERSION, YEAR

BANNER_ART = r"""
  ██████╗ ███████╗ ██████╗██╗  ██╗ ██████╗
 ██╔═══██╗██╔════╝██╔════╝██║  ██║██╔═══██╗
 ██║   ██║█████╗  ██║     ███████║██║   ██║
 ██║   ██║██╔══╝  ██║     ██╔══██║██║   ██║
 ╚██████╔╝███████╗╚██████╗██║  ██║╚██████╔╝
  ╚═════╝ ╚══════╝ ╚═════╝╚═╝  ╚═╝ ╚═════╝"""


def show_banner(subtitle: str = "ICMP Host Discovery & Ping Sweep"):
    clear()
    print(color(BANNER_ART, C.CYAN))
    print(
        color(f"  {TOOL}", C.MAGENTA) +
        color(f"  —  {subtitle}  {VERSION}", C.WHITE)
    )
    print(
        color(f"  {DEV}", C.CYAN) +
        color(f"  ·  {SITE}", C.CYAN) +
        color(f"  ·  {YEAR}", C.DIM)
    )
    root_badge = (
        color("  [root]", C.GREEN) if IS_ROOT
        else color("  [no-root — raw-ICMP limited]", C.YELLOW)
    )
    print(root_badge)
    print(SEP)

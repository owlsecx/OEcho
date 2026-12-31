from __future__ import annotations

import os
import sys

from .logsetup import log

class C:
    RED     = "\033[91m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    CYAN    = "\033[96m"
    WHITE   = "\033[97m"
    BOLD    = "\033[1m"
    RESET   = "\033[0m"
    MAGENTA = "\033[95m"
    BLUE    = "\033[94m"
    DIM     = "\033[2m"
    ORANGE  = "\033[38;5;208m"
    UNDER   = "\033[4m"

    # Disable all codes when stdout is not a tty (piped/redirect)
    @classmethod
    def disable(cls):
        for attr in ("RED","GREEN","YELLOW","CYAN","WHITE",
                     "BOLD","RESET","MAGENTA","BLUE",
                     "DIM","ORANGE","UNDER"):
            setattr(cls, attr, "")


if not sys.stdout.isatty():
    C.disable()


def color(text, clr):  return clr + str(text) + C.RESET


def clear():
    if sys.stdout.isatty():
        os.system("cls" if os.name == "nt" else "clear")


def pause():
    try:
        input(color("\n[↩] Press Enter to return...", C.YELLOW))
    except (EOFError, KeyboardInterrupt):
        pass


SEP  = color("─" * 66, C.CYAN)


SEP2 = color("═" * 66, C.CYAN)


def _pad(text, width: int, clr: str, align: str = "<") -> str:
    """Colour a table cell after padding it, so columns stay aligned."""
    return color(f"{str(text):{align}{width}}", clr)


def _ok(msg):   print(f"  {color('[✔]', C.GREEN)}  {msg}")


def _warn(msg): print(f"  {color('[!]', C.ORANGE)}  {msg}")


def _err(msg):  print(f"  {color('[✘]', C.RED)}  {msg}")


def _info(msg): print(f"  {color('[*]', C.CYAN)}  {msg}")


def _dbg(msg):  log.debug(msg)


def _hit(label: str, value, col=C.WHITE, width: int = 20):
    lbl = color(f"  {label:<{width}}", C.DIM)
    val = color(str(value), col)
    print(lbl + val)

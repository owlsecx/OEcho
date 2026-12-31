from __future__ import annotations

import signal
import threading
import atexit
import sys

from .cli_non_interactive_mode import _cli
from .colour_design_system import C, clear, color
from .identity_constants import DEV, SITE, TOOL
from .main_menu import main_menu


def single_interrupt() -> None:
    """Make one Ctrl+C count once.

    A packaged program receives it twice, and the second one would break off
    the clean-up that the first one started."""
    armed = True

    def rearm():
        nonlocal armed
        armed = True

    def handler(signum, frame):
        nonlocal armed
        if not armed:           # the second one arrives while the first is raised
            return
        armed = False
        timer = threading.Timer(0.7, rearm)
        timer.daemon = True
        timer.start()
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, handler)
    atexit.register(signal.signal, signal.SIGINT, signal.SIG_IGN)


def main() -> None:
    single_interrupt()
    # If any CLI flags given -> non-interactive mode
    if len(sys.argv) > 1:
        try:
            _cli()
        except RuntimeError as exc:
            print(f"[✘] {exc}", file=sys.stderr)
            sys.exit(1)
        except KeyboardInterrupt:
            print("\n[!] Interrupted.", file=sys.stderr)
            sys.exit(0)
    else:
        try:
            main_menu()
        except KeyboardInterrupt:
            clear()
            print(color(
                f"\n  [!] {TOOL} interrupted.  {DEV}  ·  {SITE}\n",
                C.YELLOW,
            ))
            sys.exit(0)


if __name__ == "__main__":
    main()

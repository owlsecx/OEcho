from __future__ import annotations

import sys

from .cli_non_interactive_mode import _cli
from .colour_design_system import C, clear, color
from .identity_constants import DEV, SITE, TOOL
from .main_menu import main_menu


def main() -> None:
    # If any CLI flags given -> non-interactive mode
    if len(sys.argv) > 1:
        try:
            _cli()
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

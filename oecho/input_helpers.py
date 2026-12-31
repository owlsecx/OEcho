from __future__ import annotations

from .colour_design_system import C, color

def _ask(prompt: str, default: str = "") -> str:
    suffix = color(f" [{default}]", C.DIM) if default else ""
    try:
        raw = input(
            color(f"[»] {prompt}", C.CYAN) + suffix + color(": ", C.CYAN)
        ).strip()
    except (EOFError, KeyboardInterrupt):
        raw = ""
    return raw if raw else default


def _confirm(prompt: str, default: bool = True) -> bool:
    yn = "y/n" if not default else "Y/n"
    raw = _ask(f"{prompt} ({yn})", "y" if default else "n").lower()
    return raw in ("y", "yes", "1")

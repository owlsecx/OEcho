from __future__ import annotations

import ipaddress
import json
from pathlib import Path
from typing import Dict, List

from .colour_design_system import C, _ok, _pad, color
from .htmlkit import html_page, html_table, html_tiles
from .identity_constants import DEV, SITE, TOOL, VERSION

# ═══════════════════════════════════════════════════════════════
#  COMPARISON OF TWO SWEEPS
# ═══════════════════════════════════════════════════════════════

def load_sweep(path: str) -> Dict:
    """Read a saved JSON report; raises OSError / ValueError."""
    try:
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"{path}: not valid JSON ({exc})")
    if (not isinstance(data, dict) or not isinstance(data.get("live_hosts"), list)
            or (data.get("meta") or {}).get("tool") != TOOL):
        raise ValueError(f"{path}: not an {TOOL} JSON report")
    return data


def scanned_networks(ips: List[str]) -> List[str]:
    """The swept addresses as a short list of networks."""
    parts = []
    for version in (4, 6):
        nets = [ipaddress.ip_network(ip.split("%")[0]) for ip in ips
                if ipaddress.ip_address(ip.split("%")[0]).version == version]
        parts += [str(n) for n in ipaddress.collapse_addresses(nets)]
    return parts


def _was_scanned(ip: str, report: Dict) -> bool:
    nets = report["meta"].get("scanned")
    if nets is None:
        return True                      # report of an earlier version
    address = ipaddress.ip_address(ip.split("%")[0])
    return any(address.version == n.version and address in n for n in map(ipaddress.ip_network, nets))


def compare_sweeps(old: Dict, new: Dict) -> Dict[str, List[Dict]]:
    """Hosts that appeared, vanished, or answer from another network card."""
    a = {h["ip"]: h for h in old["live_hosts"]}
    b = {h["ip"]: h for h in new["live_hosts"]}
    macs_before = {h["mac"]: ip for ip, h in a.items() if h.get("mac")}
    diff: Dict[str, List[Dict]] = {"new": [], "gone": [], "changed": []}
    for ip, host in b.items():
        before = a.get(ip)
        if before is None:
            note = "" if _was_scanned(ip, old) else "not scanned before"
            moved = macs_before.get(host.get("mac") or "-")
            if moved and moved not in b:
                note = f"same card was at {moved}"
            diff["new"].append(dict(host, note=note))
        elif before.get("mac") and host.get("mac") and before["mac"] != host["mac"]:
            diff["changed"].append(dict(host, note=(
                f"card changed from {before['mac']}" + (f" ({before['vendor']})" if before.get("vendor") else ""))))
    for ip, host in a.items():
        if ip not in b and _was_scanned(ip, new):
            diff["gone"].append(dict(host, note=""))
    return diff


DIFF_TITLES = {"new": "New hosts", "gone": "Gone", "changed": "Other network card"}


def is_alarm(diff: Dict) -> bool:
    """A host nobody saw before, or an address taken over by another card."""
    return bool(diff["changed"]) or any(h["note"] != "not scanned before" for h in diff["new"])


def print_diff(diff: Dict) -> None:
    for kind, clr in (("new", C.GREEN), ("gone", C.RED), ("changed", C.ORANGE)):
        if not diff[kind]:
            continue
        print()
        print(color(f"  ┌─ {DIFF_TITLES[kind].upper()} ({len(diff[kind])})", C.YELLOW + C.BOLD))
        for h in diff[kind]:
            about = "  ".join(x for x in (h.get("mac"), h.get("vendor"), h.get("hostname"), h["note"]) if x)
            print(f"  {_pad(h['ip'], 26, clr)}  {color(about, C.DIM)}")
    if not any(diff.values()):
        _ok("No differences.")


def diff_html(diff: Dict, old: Dict, new: Dict) -> str:
    body = html_tiles([(t, len(diff[k]), "host(s)") for k, t in DIFF_TITLES.items()]
                      + [("Up before", len(old["live_hosts"]), "hosts"), ("Up now", len(new["live_hosts"]), "hosts")])
    for kind, title in DIFF_TITLES.items():
        if diff[kind]:
            body += f"<h2>{title}</h2>" + html_table(["Address", "MAC", "Vendor", "Host name", "Note"], [
                [h["ip"], h.get("mac", ""), h.get("vendor", ""), h.get("hostname", ""), h["note"]] for h in diff[kind]])
    if not any(diff.values()):
        body += "<h2>No differences</h2>"
    return html_page(TOOL, VERSION, f"{DEV} · {SITE}", "sweep comparison",
                     [("Old", old["meta"].get("started", "")), ("New", new["meta"].get("started", ""))], body)

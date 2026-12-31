from __future__ import annotations

import ipaddress
import os
import re
import subprocess
from pathlib import Path
from typing import Dict, List

from .colour_design_system import _dbg

# ═══════════════════════════════════════════════════════════════
#  NEIGHBOURS — MAC ADDRESSES, VENDORS, IPv6 ON THE LAN
# ═══════════════════════════════════════════════════════════════

# Vendor lists that Linux packages install (ieee-data, arp-scan, nmap, wireshark)
OUI_FILES = (
    "/usr/share/ieee-data/oui.txt", "/usr/share/ieee-data/mam.txt", "/usr/share/ieee-data/oui36.txt",
    "/usr/share/arp-scan/ieee-oui.txt", "/usr/share/nmap/nmap-mac-prefixes",
    "/usr/share/wireshark/manuf",
)
_vendors: Dict[str, str] = {}
_vendors_read: List[bool] = []


def _load_vendors() -> None:
    _vendors_read.append(True)
    for path in OUI_FILES:
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            if line.startswith("#"):
                continue
            # "286FB9     (base 16)  Nokia", "286FB9 Nokia", "28:6F:B9<tab>Nokia<tab>Nokia Corp"
            m = re.match(r"([0-9A-Fa-f]{6}|[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){2})\s+(?:\(base 16\)\s+)?(\S.*)", line)
            if m and "(hex)" not in line:
                _vendors.setdefault(re.sub("[:-]", "", m.group(1)).upper(), m.group(2).split("\t")[-1].strip()[:60])


def mac_vendor(mac: str) -> str:
    """Manufacturer of a network card, "" when unknown."""
    plain = re.sub("[:-]", "", mac or "").upper()
    if len(plain) != 12:
        return ""
    if int(plain[1], 16) & 2:
        return "(private address)"       # chosen by the device, belongs to no vendor
    if not _vendors_read:
        _load_vendors()
    return _vendors.get(plain[:6], "")


def _arp_table() -> Dict[str, str]:
    """IPv4 address → MAC of every neighbour the kernel has resolved."""
    found = {}
    try:
        for line in Path("/proc/net/arp").read_text().splitlines()[1:]:
            part = line.split()
            if len(part) >= 6 and int(part[2], 16) & 2 and part[3] != "00:00:00:00:00:00":
                found[part[0]] = part[3]
    except (OSError, ValueError) as exc:
        _dbg(f"arp table: {exc}")
    return found


def _ip_command(*args: str) -> str:
    try:
        return subprocess.run(["ip", *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=5).stdout.decode("utf-8", "ignore")
    except (OSError, subprocess.SubprocessError) as exc:
        _dbg(f"ip {args}: {exc}")
        return ""


def known_macs() -> Dict[str, str]:
    """Address → MAC for neighbours (IPv4 and IPv6) and for this machine."""
    found = _arp_table()
    for line in _ip_command("-6", "neigh").splitlines():
        m = re.match(r"(\S+) dev (\S+) lladdr (\S+)", line)
        if m:
            found[m.group(1)] = found[f"{m.group(1)}%{m.group(2)}"] = m.group(3)
    for line in _ip_command("-o", "addr").splitlines():
        part = line.split()
        if len(part) > 3 and part[2] in ("inet", "inet6"):
            try:
                mac = Path(f"/sys/class/net/{part[1]}/address").read_text().strip()
            except OSError:
                continue
            if mac and mac != "00:00:00:00:00:00":
                address = part[3].split("/")[0]
                found[address] = found[f"{address}%{part[1]}"] = mac
    return found


def add_macs(results: List[Dict]) -> None:
    """Fill in MAC and vendor for hosts of the local network."""
    macs = known_macs()
    for res in results:
        res["mac"]    = macs.get(res["ip"], "")
        res["vendor"] = mac_vendor(res["mac"])


def lan_interfaces() -> List[str]:
    """Interfaces that are up and have a link-local IPv6 address."""
    names = []
    for line in _ip_command("-6", "-o", "addr", "show", "up", "scope", "link").splitlines():
        part = line.split()
        if len(part) > 1 and part[1] not in names:
            names.append(part[1])
    return names


def ipv6_neighbours(interface: str, seconds: int = 3) -> List[str]:
    """Ask every IPv6 host on the link to answer; an IPv6 network is far too
    large to try the addresses one by one."""
    env = {**os.environ, "LC_ALL": "C"}
    try:
        out = subprocess.run(
            ["ping", "-6", "-n", "-c", "2", "-i", "1", "-w", str(seconds), f"ff02::1%{interface}"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=seconds + 5, env=env)
    except FileNotFoundError:
        raise RuntimeError("The 'ping' command is not installed — install iputils-ping.")
    except subprocess.TimeoutExpired:
        return []
    text = out.stdout.decode("utf-8", "ignore")
    found = []
    for address in re.findall(r"bytes from ([0-9a-fA-F:.]+)(?:%\S+?)?: icmp_seq", text):
        try:
            name = f"{ipaddress.IPv6Address(address)}%{interface}"
        except ValueError:
            continue
        if name not in found:
            found.append(name)
    return found


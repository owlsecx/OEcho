from __future__ import annotations

import os
import socket
import struct
import time
from typing import Optional, Tuple

from .colour_design_system import _dbg
from .identity_constants import TTL_OS

def _ttl_os(ttl: Optional[int]) -> str:
    if ttl is None:
        return ""
    # Round up to nearest common TTL boundary
    for threshold in (64, 128, 255):
        if ttl <= threshold:
            return TTL_OS.get((threshold, threshold), f"TTL={ttl}")
    return f"TTL={ttl}"


def _parse_ttl(text: str) -> Optional[int]:
    """Extract TTL value from ping output text."""
    for token in text.split():
        low = token.lower()
        if low.startswith("ttl="):
            try:
                return int(low.split("=")[1])
            except Exception:
                pass
    return None


ICMP_ECHO_REQUEST = 8


def _checksum(data: bytes) -> int:
    s = 0
    for i in range(0, len(data) - 1, 2):
        s += (data[i] << 8) + data[i + 1]
    if len(data) % 2:
        s += data[-1] << 8
    s  = (s >> 16) + (s & 0xFFFF)
    s += (s >> 16)
    return ~s & 0xFFFF


def _raw_ping(ip: str, timeout_s: float = 1.0,
              seq: int = 1) -> Tuple[bool, Optional[float], Optional[int]]:
    """
    Raw ICMP echo — Linux root only, IPv4.
    Returns (alive, rtt_ms, ttl).
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP) as sock:
            sock.connect((ip, 0))
            target  = socket.inet_aton(ip)
            ident   = os.getpid() & 0xFFFF
            payload = b"owlsec-oecho-" + bytes(43)
            # "!" = network byte order, the order the checksum is defined in
            chksum  = _checksum(struct.pack("!BBHHH", ICMP_ECHO_REQUEST, 0, 0, ident, seq) + payload)
            packet  = struct.pack("!BBHHH", ICMP_ECHO_REQUEST, 0, chksum, ident, seq) + payload

            t0       = time.perf_counter()
            deadline = t0 + timeout_s
            sock.send(packet)
            while True:
                left = deadline - time.perf_counter()
                if left <= 0:
                    return False, None, None
                sock.settimeout(left)
                data    = sock.recv(2048)
                elapsed = (time.perf_counter() - t0) * 1000
                start   = (data[0] & 0x0F) * 4      # IP header length
                # A raw socket also sees the replies meant for other probes
                if len(data) < start + 8 or data[12:16] != target:
                    continue
                kind, _, _, r_id, r_seq = struct.unpack("!BBHHH", data[start:start + 8])
                if kind == 0 and r_id == ident and r_seq == seq:
                    return True, round(elapsed, 2), data[8]
    except socket.timeout:
        pass
    except OSError as exc:
        _dbg(f"raw_ping({ip}): {exc}")
    return False, None, None

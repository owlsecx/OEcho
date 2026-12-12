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
    Raw ICMP echo — Linux root only.
    Returns (alive, rtt_ms, ttl).
    """
    try:
        sock = socket.socket(
            socket.AF_INET,
            socket.SOCK_RAW,
            socket.IPPROTO_ICMP,
        )
        sock.settimeout(timeout_s)
        pid     = os.getpid() & 0xFFFF
        header  = struct.pack("bbHHh", ICMP_ECHO_REQUEST, 0, 0, pid, seq)
        payload = b"owlsec-oecho-" + bytes(43)
        chksum  = _checksum(header + payload)
        header  = struct.pack("bbHHh", ICMP_ECHO_REQUEST, 0, chksum, pid, seq)
        packet  = header + payload

        t0 = time.perf_counter()
        sock.sendto(packet, (ip, 1))
        while True:
            try:
                data, _ = sock.recvfrom(1024)
            except socket.timeout:
                return False, None, None
            elapsed = (time.perf_counter() - t0) * 1000
            icmp_hdr = data[20:28]
            icmp_type, _, _, r_pid, r_seq = struct.unpack("bbHHh", icmp_hdr)
            if icmp_type == 0 and r_pid == pid and r_seq == seq:
                # Extract TTL from IP header (byte 8)
                ttl = data[8] if len(data) > 8 else None
                return True, round(elapsed, 2), ttl
    except PermissionError:
        pass
    except Exception as exc:
        _dbg(f"raw_ping({ip}): {exc}")
    finally:
        try:
            sock.close()
        except Exception:
            pass
    return False, None, None

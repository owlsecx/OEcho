from __future__ import annotations

import ipaddress
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List

from .colour_design_system import C, _pad, _warn, color
from .identity_constants import DEFAULT_RETRIES, DEFAULT_THR, DEFAULT_TOUT, MAX_THR
from .ip_target_helpers import _rdns
from .neighbours import _arp_table, add_macs, ipv6_neighbours
from .unified_ping_dispatcher import ping_host

class SweepEngine:
    """
    Thread-pool sweep with live progress bar
    and clean interrupt handling.
    """

    def __init__(
        self,
        ips:        List[str],
        threads:    int   = DEFAULT_THR,
        timeout_ms: int   = DEFAULT_TOUT,
        retries:    int   = DEFAULT_RETRIES,
        do_rdns:    bool  = False,
        use_raw:    bool  = True,
        use_arp:    bool  = True,
        verbose:    bool  = False,
        use_tcp:    bool  = True,
        silent:     bool  = False,
    ):
        self.ips        = ips
        self.threads    = max(1, min(threads, MAX_THR))
        self.use_tcp    = use_tcp
        self.interrupted = False
        self.timeout_ms = timeout_ms
        self.retries    = retries
        self.do_rdns    = do_rdns
        self.use_raw    = use_raw
        self.use_arp    = use_arp
        self.verbose    = verbose
        self.silent     = silent        # no live list, only the result

        self.results    : List[Dict]    = []
        self._lock      = threading.Lock()
        self._plock     = threading.Lock()
        self._stop      = threading.Event()
        self._counter   = {"done": 0, "alive": 0}
        self._neighbours_before = set(_arp_table())

    def _probe(self, ip: str):
        if self._stop.is_set():
            return

        res = ping_host(
            ip,
            timeout_ms = self.timeout_ms,
            retries    = self.retries,
            use_raw    = self.use_raw,
            use_arp    = self.use_arp,
            use_tcp    = self.use_tcp,
        )
        if not res["alive"] and ip not in self._neighbours_before and ip in _arp_table():
            # It ignored every probe, but its card answered the ARP request
            res.update(alive=True, method="arp-reply")
        # outside the lock: a slow name server must not hold up the other threads
        res["hostname"] = _rdns(ip) if res["alive"] and self.do_rdns else ""

        with self._lock:
            self._counter["done"] += 1
            if res["alive"]:
                self._counter["alive"] += 1
                self.results.append(res)

        if res["alive"] and not self.silent:
            rtt_s = (color(f"{res['rtt']:.1f}ms", C.YELLOW)
                     if res["rtt"] is not None else "")
            hn_s  = (color(f"  ▸ {res['hostname'][:42]}", C.DIM)
                     if res.get("hostname") else "")
            os_s  = (color(f"  [{res['os_hint']}]", C.MAGENTA)
                     if res.get("os_hint") else "")
            mth_s = (color(f"  ({res['method']})", C.DIM)
                     if self.verbose else "")
            with self._plock:
                self._clear_bar()
                print(
                    f"  {color('[UP]', C.GREEN + C.BOLD)}"
                    f"  {_pad(ip, 18, C.WHITE)}"
                    f"  {rtt_s}{os_s}{hn_s}{mth_s}"
                )

    def _clear_bar(self):
        if sys.stdout.isatty():
            print("\r" + " " * 90 + "\r", end="")

    def _progress_thread(self, total: int):
        bar_width = 40
        while not self._stop.wait(0.3):
            with self._lock:
                done  = self._counter["done"]
                alive = self._counter["alive"]
            pct   = done / total * 100 if total else 0
            n     = int(pct / 100 * bar_width)
            bar   = (color("█" * n, C.CYAN) +
                     color("░" * (bar_width - n), C.DIM))
            line  = (
                f"\r  [{bar}]"
                f"  {color(f'{pct:.1f}%', C.YELLOW)}"
                f"  {color(f'up={alive}', C.GREEN)}"
                f"  {color(f'{done}/{total}', C.DIM)}   "
            )
            with self._plock:
                print(line, end="", flush=True)

    def run(self) -> List[Dict]:
        prog_t = None
        if sys.stdout.isatty() and not self.silent:
            prog_t = threading.Thread(
                target  = self._progress_thread,
                args    = (len(self.ips),),
                daemon  = True,
            )

        if not self.silent:
            print()
            print(color("  ┌─ LIVE DISCOVERY", C.YELLOW + C.BOLD))
            print()
        if prog_t:
            prog_t.start()

        ex    = ThreadPoolExecutor(max_workers=self.threads)
        futs  = [ex.submit(self._probe, ip) for ip in self.ips]
        fatal = None
        try:
            for f in as_completed(futs):
                f.result()
        except KeyboardInterrupt:
            self.interrupted = True
        except RuntimeError as exc:         # no way to ping at all
            fatal = exc
        finally:
            self._stop.set()                # waiting probes return at once
            for f in futs:
                f.cancel()
            ex.shutdown(wait=True)
            if prog_t:
                prog_t.join(timeout=1.0)
                self._clear_bar()
        if fatal:
            raise fatal
        if self.interrupted:
            _warn(f"Sweep interrupted — {self._counter['done']} of {len(self.ips)} hosts checked.")
        add_macs(self.results)
        return self.sorted_results()

    def sorted_results(self) -> List[Dict]:
        def _sort_key(r):
            addr = ipaddress.ip_address(r["ip"].split("%")[0])
            return addr.version, int(addr)
        return sorted(self.results, key=_sort_key)

    def stats(self) -> Dict:
        rtts = [r["rtt"] for r in self.results if r.get("rtt")]
        return {
            "total":   len(self.ips),
            "alive":   len(self.results),
            "dead":    len(self.ips) - len(self.results),
            "min_rtt": min(rtts) if rtts else None,
            "max_rtt": max(rtts) if rtts else None,
            "avg_rtt": round(statistics.mean(rtts), 2) if rtts else None,
            "med_rtt": round(statistics.median(rtts), 2) if rtts else None,
        }


def ping_ipv6_lan(interface: str, timeout_ms: int = DEFAULT_TOUT, do_rdns: bool = False) -> List[Dict]:
    """Every IPv6 host that answers on one link, with answer time and card."""
    found = ipv6_neighbours(interface)
    if not found:
        return []
    engine = SweepEngine(ips=found, timeout_ms=timeout_ms, retries=2, do_rdns=do_rdns, use_tcp=False)
    seen = {r["ip"] for r in engine.run()}
    # answering the group call is enough proof, even if the second ping was lost
    late = [{"ip": ip, "alive": True, "rtt": None, "ttl": None, "os_hint": "", "method": "multicast",
             "retries": 0, "hostname": ""} for ip in found if ip not in seen]
    add_macs(late)
    engine.results += late
    return engine.sorted_results()

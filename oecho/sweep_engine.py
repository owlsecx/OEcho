from __future__ import annotations

import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List

from .colour_design_system import C, _dbg, _warn, color
from .identity_constants import DEFAULT_RETRIES, DEFAULT_THR, DEFAULT_TOUT, MAX_THR
from .ip_target_helpers import _rdns
from .unified_ping_dispatcher import ping_host

class SweepEngine:
    """
    Thread-pool sweep with live progress bar,
    adaptive throttling and clean interrupt handling.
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
    ):
        self.ips        = ips
        self.threads    = min(threads, MAX_THR)
        self.timeout_ms = timeout_ms
        self.retries    = retries
        self.do_rdns    = do_rdns
        self.use_raw    = use_raw
        self.use_arp    = use_arp
        self.verbose    = verbose

        self.results    : List[Dict]    = []
        self._lock      = threading.Lock()
        self._plock     = threading.Lock()
        self._stop      = threading.Event()
        self._counter   = {"done": 0, "alive": 0}

    def _probe(self, ip: str):
        if self._stop.is_set():
            return

        res = ping_host(
            ip,
            timeout_ms = self.timeout_ms,
            retries    = self.retries,
            use_raw    = self.use_raw,
            use_arp    = self.use_arp,
        )

        with self._lock:
            self._counter["done"] += 1
            if res["alive"]:
                self._counter["alive"] += 1
                if self.do_rdns:
                    res["hostname"] = _rdns(ip)
                else:
                    res["hostname"] = ""
                self.results.append(res)

        if res["alive"]:
            rtt_s = (color(f"{res['rtt']:.1f}ms", C.YELLOW)
                     if res["rtt"] is not None else "")
            hn_s  = (color(f"  ▸ {res['hostname'][:42]}", C.DIM)
                     if res.get("hostname") else "")
            os_s  = (color(f"  [{res['os_hint']}]", C.MAGENTA)
                     if res.get("os_hint") else "")
            mth_s = (color(f"  ({res['method']})", C.DIM)
                     if self.verbose else "")
            with self._plock:
                print(
                    f"\r  {color('[UP]', C.GREEN + C.BOLD)}"
                    f"  {color(ip, C.WHITE):<18}"
                    f"  {rtt_s}{os_s}{hn_s}{mth_s}"
                    + " " * 10
                )

    def _progress_thread(self, total: int):
        bar_width = 40
        while not self._stop.is_set():
            time.sleep(0.3)
            with self._lock:
                done  = self._counter["done"]
                alive = self._counter["alive"]
            pct   = done / total * 100 if total else 0
            n     = int(pct / 100 * bar_width)
            bar   = (color("█" * n, C.CYAN) +
                     color("░" * (bar_width - n), C.DIM))
            eta_s = ""
            line  = (
                f"\r  [{bar}]"
                f"  {color(f'{pct:.1f}%', C.YELLOW)}"
                f"  {color(f'up={alive}', C.GREEN)}"
                f"  {color(f'{done}/{total}', C.DIM)}"
                f"{eta_s}   "
            )
            with self._plock:
                print(line, end="", flush=True)

    def run(self) -> List[Dict]:
        total    = len(self.ips)
        prog_t   = threading.Thread(
            target  = self._progress_thread,
            args    = (total,),
            daemon  = True,
        )

        print()
        print(color("  ┌─ LIVE DISCOVERY", C.YELLOW + C.BOLD))
        print()
        prog_t.start()

        try:
            with ThreadPoolExecutor(max_workers=self.threads) as ex:
                futs = {ex.submit(self._probe, ip): ip for ip in self.ips}
                for f in as_completed(futs):
                    if self._stop.is_set():
                        ex.shutdown(wait=False, cancel_futures=True)
                        break
                    try:
                        f.result()
                    except Exception as exc:
                        _dbg(f"future error: {exc}")
        except KeyboardInterrupt:
            _warn("\nSweep interrupted by user.")
            self._stop.set()
        finally:
            self._stop.set()
            prog_t.join(timeout=1.0)
            print("\r" + " " * 90 + "\r", end="")

        return self.sorted_results()

    def sorted_results(self) -> List[Dict]:
        def _sort_key(r):
            try:
                return [int(x) for x in r["ip"].split(".")]
            except Exception:
                return [0, 0, 0, 0]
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

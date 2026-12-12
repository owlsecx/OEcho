from __future__ import annotations

import time
from datetime import datetime

from .banner import show_banner
from .colour_design_system import C, SEP, _err, _hit, _info, _warn, color, pause
from .identity_constants import DEFAULT_RETRIES, DEFAULT_THR, DEFAULT_TOUT, IS_LINUX, IS_ROOT, MAX_THR
from .input_helpers import _ask, _confirm
from .ip_target_helpers import _gen_ips_cidr, _gen_ips_range, _load_host_file
from .report_writers import _save_reports
from .sweep_engine import SweepEngine
from .unified_ping_dispatcher import _latency_stats

def _print_sweep_summary(ips, results, elapsed):
    rtts = [r["rtt"] for r in results if r.get("rtt")]
    print()
    print(SEP)
    print(color("  ┌─ SWEEP SUMMARY", C.YELLOW + C.BOLD))
    _hit("Hosts scanned",  f"{len(ips):,}")
    _hit("Live hosts",     f"{len(results):,}",              C.GREEN)
    _hit("Dead / filtered",f"{len(ips)-len(results):,}",     C.DIM)
    _hit("Elapsed",        f"{elapsed:.2f}s")
    _hit("Scan rate",      f"{len(ips)/elapsed:.0f} hosts/s" if elapsed else "—", C.DIM)
    if rtts:
        st = _latency_stats(rtts)
        _hit("RTT min/avg/max",
             f"{st['min']:.1f} / {st['avg']:.1f} / {st['max']:.1f}ms",
             C.CYAN)
        _hit("RTT p50/p90/p99",
             f"{st['p50']:.1f} / {st['p90']:.1f} / {st['p99']:.1f}ms",
             C.CYAN)
    print(SEP)


def _print_live_table(results):
    if not results:
        _info("No live hosts found.")
        _warn("ICMP may be blocked or filtered by firewall.")
        return
    print()
    print(color("  ┌─ LIVE HOSTS", C.YELLOW + C.BOLD))
    print(
        color(f"  {'IP':<18}{'RTT':>9}  {'TTL':>5}  {'OS':^24}  HOSTNAME", C.DIM)
    )
    print(color("  " + "─" * 64, C.DIM))
    for r in results:
        rtt_s = f"{r['rtt']:.1f}ms" if r.get("rtt") else "—"
        ttl_s = str(r["ttl"]) if r.get("ttl") else "—"
        os_s  = r.get("os_hint", "")[:22]
        hn_s  = r.get("hostname", "")[:30]
        print(
            f"  {color('●', C.GREEN)}"
            f"  {color(r['ip'], C.WHITE):<18}"
            f"  {color(rtt_s, C.YELLOW):>9}"
            f"  {color(ttl_s, C.DIM):>5}"
            f"  {color(os_s, C.MAGENTA):<26}"
            f"  {color(hn_s, C.DIM)}"
        )


def action_sweep():
    show_banner("Ping Sweep — CIDR / Range / File")

    # ── Target input ──────────────────────────────────────────
    print(color("  ┌─ TARGET MODE", C.YELLOW + C.BOLD))
    print()
    print(f"  {color('[1]', C.GREEN)} CIDR          "
          f"{color('192.168.1.0/24', C.DIM)}")
    print(f"  {color('[2]', C.GREEN)} IP Range       "
          f"{color('192.168.1.1 → 192.168.1.254', C.DIM)}")
    print(f"  {color('[3]', C.GREEN)} Host-list file "
          f"{color('targets.txt  (IPs, CIDRs, hostnames)', C.DIM)}")
    print()
    mode = _ask("Mode", "1")

    ips = []
    try:
        if mode == "1":
            cidr = _ask("CIDR", "192.168.1.0/24")
            ips  = _gen_ips_cidr(cidr)
        elif mode == "2":
            s   = _ask("Start IP", "192.168.1.1")
            e   = _ask("End IP",   "192.168.1.254")
            ips = _gen_ips_range(s, e)
        elif mode == "3":
            fp  = _ask("File path", "targets.txt")
            ips = _load_host_file(fp)
        else:
            _err("Invalid mode."); pause(); return
    except Exception as ex:
        _err(str(ex)); pause(); return

    if not ips:
        _err("No IPs generated / loaded."); pause(); return

    # ── Settings ──────────────────────────────────────────────
    print()
    print(color("  ┌─ SETTINGS", C.YELLOW + C.BOLD))
    try:
        threads    = int(_ask("Threads",      str(DEFAULT_THR)))
        timeout_ms = int(_ask("Timeout (ms)", str(DEFAULT_TOUT)))
        retries    = int(_ask("Retries",      str(DEFAULT_RETRIES)))
        threads    = max(1, min(threads, MAX_THR))
        timeout_ms = max(50, min(timeout_ms, 15_000))
        retries    = max(1, min(retries, 5))
    except ValueError:
        _err("Invalid number."); pause(); return

    do_rdns = _confirm("Resolve hostnames (rDNS)?", default=False)
    verbose = _confirm("Verbose mode (show method)?", default=False)

    # ── Export format ─────────────────────────────────────────
    print()
    print(color("  ┌─ EXPORT FORMAT", C.YELLOW + C.BOLD))
    print(f"  {color('[T]', C.GREEN)} TXT   "
          f"{color('[J]', C.GREEN)} JSON  "
          f"{color('[C]', C.GREEN)} CSV   "
          f"{color('[A]', C.GREEN)} All")
    fmt_input = _ask("Format(s)", "T").upper()
    fmt_map = {
        "T": ("txt",),
        "J": ("json",),
        "C": ("csv",),
        "A": ("txt", "json", "csv"),
    }
    export_fmts = fmt_map.get(fmt_input, ("txt",))

    # ── Confirmation ──────────────────────────────────────────
    print()
    print(SEP)
    _hit("Total IPs",  f"{len(ips):,}")
    _hit("Threads",    threads,     C.CYAN)
    _hit("Timeout",    f"{timeout_ms}ms")
    _hit("Retries",    retries)
    _hit("rDNS",       "yes" if do_rdns else "no")
    _hit("Raw ICMP",   "yes (root)" if IS_ROOT else "no (subprocess)")
    _hit("ARP fallback","yes" if IS_LINUX and IS_ROOT else "no")
    _hit("Export",     ", ".join(export_fmts).upper())
    print(SEP)
    print()

    if len(ips) > 5_000:
        _warn(f"{len(ips):,} hosts — large sweep, this may take a while.")
        if not _confirm("Continue?"):
            pause(); return

    # ── Run ───────────────────────────────────────────────────
    ts      = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    t_start = time.time()

    engine  = SweepEngine(
        ips        = ips,
        threads    = threads,
        timeout_ms = timeout_ms,
        retries    = retries,
        do_rdns    = do_rdns,
        verbose    = verbose,
    )

    _info(f"Sweep started: {color(ts, C.WHITE)}")
    results = engine.run()
    elapsed = time.time() - t_start

    # ── Results ───────────────────────────────────────────────
    _print_sweep_summary(ips, results, elapsed)
    _print_live_table(results)

    # ── Export ────────────────────────────────────────────────
    print()
    if results and _confirm("Save report?"):
        _save_reports(ips, results, elapsed, ts,
                      threads, timeout_ms, retries,
                      formats=export_fmts)

    pause()

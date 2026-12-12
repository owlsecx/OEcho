from __future__ import annotations

import argparse
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

from . import identity_constants
from .identity_constants import DEFAULT_RETRIES, DEFAULT_THR, DEFAULT_TOUT, REPORT_DIR, TOOL, VERSION
from .ip_target_helpers import _gen_ips_cidr, _gen_ips_range, _load_host_file, _resolve
from .report_writers import _save_reports
from .sweep_engine import SweepEngine
from .traceroute import _traceroute
from .unified_ping_dispatcher import _is_excluded, _latency_stats, _parse_excludes, _save_jsonl, action_sandbox, ping_host

def _cli():
    """
    Non-interactive mode for scripting / OS integration.
    Example:
      oecho --sweep 192.168.1.0/24 --threads 200 --json
      oecho --ping 192.168.1.1 --count 10
      oecho --monitor 8.8.8.8 --interval 5
      oecho --trace 8.8.8.8
    """
    p = argparse.ArgumentParser(
        prog        = "oecho",
        description = f"{TOOL} {VERSION} — ICMP Host Discovery",
        formatter_class = argparse.RawTextHelpFormatter,
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--sweep",   metavar="TARGET",
                      help="CIDR, range (start-end), or file path")
    mode.add_argument("--ping",    metavar="HOST",
                      help="Single host multi-packet ping")
    mode.add_argument("--monitor", metavar="HOST",
                      help="Continuous monitor")
    mode.add_argument("--trace",   metavar="HOST",
                      help="Traceroute")

    p.add_argument("--threads",   type=int,   default=DEFAULT_THR)
    p.add_argument("--timeout",   type=int,   default=DEFAULT_TOUT,
                   help="Timeout in ms")
    p.add_argument("--retries",   type=int,   default=DEFAULT_RETRIES)
    p.add_argument("--count",     type=int,   default=4,
                   help="Packets for --ping")
    p.add_argument("--interval",  type=int,   default=5,
                   help="Seconds between probes for --monitor")
    p.add_argument("--rdns",      action="store_true",
                   help="Enable reverse DNS")
    p.add_argument("--txt",       action="store_true")
    p.add_argument("--json",      action="store_true")
    p.add_argument("--csv",       action="store_true")
    p.add_argument("--verbose",   action="store_true")
    p.add_argument("--end",       metavar="END_IP",
                   help="End IP for range sweep")
    p.add_argument("--exclude",   default="",
                   help="Comma-separated IPs/CIDRs to skip")
    p.add_argument("--jsonl",     action="store_true",
                   help="Also write JSONL stream report")
    p.add_argument("--no-tcp",    action="store_true",
                   help="Disable TCP connect-ping fallback")
    p.add_argument("--sandbox",   action="store_true",
                   help="Offline self-test (no network sweep)")

    p.add_argument("--version", action="version", version=f"{TOOL} {VERSION}")

    args = p.parse_args()
    if args.sandbox:
        action_sandbox()
        return

    if getattr(args, "no_tcp", False):
        identity_constants.ENABLE_TCP_FALLBACK = False

    if args.sweep:
        # Parse target type
        t = args.sweep
        try:
            if "/" in t:
                ips = _gen_ips_cidr(t)
            elif "-" in t and args.end is None:
                # notation: 192.168.1.1-192.168.1.50
                parts = t.split("-", 1)
                ips = _gen_ips_range(parts[0], parts[1])
            elif args.end:
                ips = _gen_ips_range(t, args.end)
            elif Path(t).exists():
                ips = _load_host_file(t)
            else:
                ips = [t]
        except Exception as e:
            print(f"[✘] {e}", file=sys.stderr)
            sys.exit(1)

        if getattr(args, "exclude", ""):
            ex = _parse_excludes(args.exclude)
            before = len(ips)
            ips = [ip for ip in ips if not _is_excluded(ip, ex)]
            print(f"[*] Excluded {before - len(ips)} host(s); {len(ips)} remain")

        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        t0 = time.time()
        engine = SweepEngine(
            ips        = ips,
            threads    = args.threads,
            timeout_ms = args.timeout,
            retries    = args.retries,
            do_rdns    = args.rdns,
            verbose    = args.verbose,
        )
        results = engine.run()
        elapsed = time.time() - t0

        fmts = []
        if args.txt  or not (args.json or args.csv): fmts.append("txt")
        if args.json: fmts.append("json")
        if args.csv:  fmts.append("csv")
        _save_reports(ips, results, elapsed, ts,
                      args.threads, args.timeout, args.retries,
                      formats=fmts)
        if getattr(args, "jsonl", False):
            REPORT_DIR.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            _save_jsonl(results, REPORT_DIR / f"oecho_{stamp}.jsonl")
        rtts = [r["rtt"] for r in results if r.get("rtt")]
        if rtts:
            st = _latency_stats(rtts)
            print(f"[*] Latency p50/p90/p99: {st['p50']}/{st['p90']}/{st['p99']} ms")

    elif args.ping:
        ip = _resolve(args.ping) or args.ping
        rtts = []
        for i in range(1, args.count + 1):
            res = ping_host(ip, timeout_ms=args.timeout, use_arp=False)
            status = "UP" if res["alive"] else "DOWN"
            rtt    = f"{res['rtt']:.1f}ms" if res.get("rtt") else "timeout"
            print(f"[{i:>2}] {status}  {rtt}")
            if res.get("rtt"):
                rtts.append(res["rtt"])
            time.sleep(1)
        if rtts:
            print(
                f"min={min(rtts):.1f}ms  "
                f"avg={statistics.mean(rtts):.1f}ms  "
                f"max={max(rtts):.1f}ms"
            )

    elif args.monitor:
        ip  = _resolve(args.monitor) or args.monitor
        seq = up = dn = 0
        try:
            while True:
                seq += 1
                res  = ping_host(ip, timeout_ms=args.timeout, use_arp=False)
                ts   = datetime.now().strftime("%H:%M:%S")
                if res["alive"]:
                    up += 1
                    rtt = f"{res['rtt']:.1f}ms" if res.get("rtt") else "?"
                    print(f"[{ts}] UP   seq={seq}  rtt={rtt}  up={up}  dn={dn}")
                else:
                    dn += 1
                    print(f"[{ts}] DOWN seq={seq}  up={up}  dn={dn}")
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print(f"\nStopped. up={up} dn={dn}")

    elif args.trace:
        ip   = _resolve(args.trace) or args.trace
        hops = _traceroute(ip)
        for h in hops:
            rtt = f"{h['rtt']:.1f}ms" if h.get("rtt") else "*"
            print(f"  {h['hop']:>3}  {h['ip']:<18}  {rtt:<10}  {h.get('hostname','')}")

    else:
        p.print_help()

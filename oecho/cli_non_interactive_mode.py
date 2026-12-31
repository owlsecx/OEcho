from __future__ import annotations

import argparse
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

from .compare import compare_sweeps, diff_html, is_alarm, load_sweep, print_diff, scanned_networks
from .identity_constants import DEFAULT_RETRIES, DEFAULT_THR, DEFAULT_TOUT, TOOL, VERSION
from .ip_target_helpers import _gen_ips_target, _resolve
from .neighbours import lan_interfaces
from .report_writers import OUTPUT_FILE, _make_report_path, _save_reports
from .sweep_engine import SweepEngine, ping_ipv6_lan
from .traceroute import _traceroute
from .unified_ping_dispatcher import _is_excluded, _latency_stats, _parse_excludes, _save_jsonl, action_sandbox, ping_host

def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _fail(msg) -> None:
    print(f"[✘] {msg}", file=sys.stderr)
    sys.exit(1)


def _finish_comparison(old, new, args) -> None:
    """Show or save what changed; exit code 3 = new host or replaced card."""
    diff = compare_sweeps(old, new)
    print_diff(diff)
    if args.output or args.html:
        try:
            out = _make_report_path("html")
            out.write_text(diff_html(diff, old, new), encoding="utf-8")
        except OSError as e:
            _fail(f"Could not save the report: {e}")
        print(f"[*] HTML report → {out}")
    sys.exit(3 if is_alarm(diff) else 0)


def _cli_ipv6(args, kinds) -> None:
    names = lan_interfaces()
    wanted = [args.ipv6_lan] if args.ipv6_lan else [n for n in names if n != "lo"] or names
    if not wanted or any(n not in names for n in wanted):
        _fail(f"No IPv6 interface {args.ipv6_lan or ''} is up (found: {', '.join(names) or 'none'})")
    ts, t0, results = datetime.now().strftime("%Y-%m-%d %H:%M:%S"), time.time(), []
    for name in wanted:
        print(f"[*] Asking all IPv6 hosts on {name}")
        try:
            results += ping_ipv6_lan(name, args.timeout, args.rdns)
        except RuntimeError as e:
            _fail(e)
    print(f"[*] {len(results)} IPv6 host(s) answered")
    if results:
        try:
            _save_reports([r["ip"] for r in results], results, time.time() - t0, ts,
                          args.threads, args.timeout, args.retries, formats=kinds or ["txt"])
        except OSError as e:
            _fail(f"Could not save the report: {e}")


def _watch(args, ips) -> None:
    """Sweep again and again; after the first round only changes are shown."""
    last, rounds = None, 0
    try:
        while True:
            rounds += 1
            engine = SweepEngine(ips=ips, threads=args.threads, timeout_ms=args.timeout, retries=args.retries,
                                 do_rdns=args.rdns, verbose=args.verbose, use_tcp=not args.no_tcp,
                                 silent=last is not None)
            hosts = engine.run()
            if engine.interrupted:
                raise KeyboardInterrupt
            now = {"meta": {"scanned": None}, "live_hosts": hosts}
            print(f"[{datetime.now():%H:%M:%S}] round {rounds}: {len(hosts)} host(s) up", flush=True)
            if last:
                diff = compare_sweeps(last, now)
                if any(diff.values()):
                    print_diff(diff)
            last = now
            time.sleep(args.watch)
    except KeyboardInterrupt:
        print(f"\nStopped after {rounds} round(s).")


def _cli():
    """
    Non-interactive mode for scripting / OS integration.
    Example:
      OEcho --sweep 192.168.1.0/24 --threads 200 --json
      OEcho --ping 192.168.1.1 --count 10
      OEcho --monitor 8.8.8.8 --interval 5
      OEcho --trace 8.8.8.8
    """
    p = argparse.ArgumentParser(
        prog        = "OEcho",
        description = f"{TOOL} {VERSION} — ICMP Host Discovery",
        formatter_class = argparse.RawTextHelpFormatter,
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--sweep",   metavar="TARGET",
                      help="CIDR, range (start-end), single host, or file path")
    mode.add_argument("--ping",    metavar="HOST",
                      help="Single host multi-packet ping")
    mode.add_argument("--monitor", metavar="HOST",
                      help="Continuous monitor")
    mode.add_argument("--trace",   metavar="HOST",
                      help="Traceroute")
    mode.add_argument("--ipv6-lan", metavar="IFACE", nargs="?", const="",
                      help="Every IPv6 host on the local link (all interfaces\nwithout a name)")
    mode.add_argument("--compare", metavar=("OLD", "NEW"), nargs=2,
                      help="New, gone and replaced hosts between two JSON reports")

    p.add_argument("--threads",   type=_positive,   default=DEFAULT_THR)
    p.add_argument("--timeout",   type=_positive,   default=DEFAULT_TOUT,
                   help="Timeout in ms")
    p.add_argument("--retries",   type=_positive,   default=DEFAULT_RETRIES)
    p.add_argument("--count",     type=_positive,   default=4,
                   help="Packets for --ping")
    p.add_argument("--interval",  type=_positive,   default=5,
                   help="Seconds between probes for --monitor")
    p.add_argument("--rdns",      action="store_true",
                   help="Enable reverse DNS")
    p.add_argument("--txt",       action="store_true")
    p.add_argument("--json",      action="store_true")
    p.add_argument("--csv",       action="store_true")
    p.add_argument("--html",      action="store_true")
    p.add_argument("-o", "--output", metavar="FILE",
                   help="One report file; the format comes from its name\n(.txt .json .csv .html)")
    p.add_argument("--baseline",  metavar="OLD",
                   help="With --sweep: compare with an earlier JSON report")
    p.add_argument("--watch",     type=_positive, metavar="SEC",
                   help="With --sweep: repeat every SEC seconds, show changes")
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
    kinds = [k for k in ("txt", "json", "csv", "html") if getattr(args, k)]
    if args.output:
        ext = Path(args.output).suffix.lower().lstrip(".")
        ext = {"htm": "html"}.get(ext, ext)
        if ext not in ("txt", "json", "csv", "html"):
            p.error("--output needs a name ending in .txt, .json, .csv or .html")
        if kinds and kinds != [ext]:
            p.error(f"--output names one .{ext} file; leave out the other formats")
        kinds = [ext]
    if (args.baseline or args.watch) and not args.sweep:
        p.error("--baseline and --watch work with --sweep")
    if args.watch and (args.baseline or args.output or kinds):
        p.error("--watch only shows changes; use --baseline for a report")
    if (args.compare or args.baseline) and kinds not in ([], ["html"]):
        p.error("a comparison is shown on screen or saved as .html")
    if args.output:
        OUTPUT_FILE["path"] = Path(args.output).expanduser()
    if args.compare:
        try:
            old, new = (load_sweep(x) for x in args.compare)
        except (OSError, ValueError) as e:
            _fail(e)
        _finish_comparison(old, new, args)
    if args.ipv6_lan is not None:
        _cli_ipv6(args, kinds)
        return
    if args.sandbox:
        action_sandbox(wait=False)
        return

    if args.sweep:
        try:
            ips = _gen_ips_target(args.sweep, args.end)
            ex  = _parse_excludes(args.exclude)
        except (OSError, ValueError) as e:
            _fail(e)
        if ex:
            before = len(ips)
            ips = [ip for ip in ips if not _is_excluded(ip, ex)]
            print(f"[*] Excluded {before - len(ips)} host(s); {len(ips)} remain")
        if not ips:
            _fail("No targets left to sweep.")

        try:
            old = load_sweep(args.baseline) if args.baseline else None
        except (OSError, ValueError) as e:
            _fail(e)
        if args.watch:
            try:
                _watch(args, ips)
            except RuntimeError as e:
                _fail(e)
            return

        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        t0 = time.time()
        engine = SweepEngine(
            ips        = ips,
            threads    = args.threads,
            timeout_ms = args.timeout,
            retries    = args.retries,
            do_rdns    = args.rdns,
            verbose    = args.verbose,
            use_tcp    = not args.no_tcp,
        )
        try:
            results = engine.run()
        except RuntimeError as e:
            _fail(e)
        elapsed = time.time() - t0

        fmts = kinds or ["txt"]
        if old and not engine.interrupted:
            print(f"[*] {len(results)} of {len(ips)} host(s) up in {elapsed:.1f}s")
            _finish_comparison(old, {"meta": {"started": ts, "scanned": scanned_networks(ips)},
                                     "live_hosts": results}, args)
        print(f"[*] {len(results)} of {len(ips)} host(s) up in {elapsed:.1f}s")
        try:
            _save_reports(ips, results, elapsed, ts,
                          args.threads, args.timeout, args.retries,
                          formats=fmts)
            if args.jsonl:
                _save_jsonl(results, _make_report_path("jsonl"))
        except OSError as e:
            _fail(f"Could not save the report: {e}")
        rtts = [r["rtt"] for r in results if r.get("rtt")]
        if rtts:
            st = _latency_stats(rtts)
            print(f"[*] Latency p50/p90/p99: {st['p50']}/{st['p90']}/{st['p99']} ms")
        if engine.interrupted:
            sys.exit(130)

    elif args.ping:
        ip = _resolve(args.ping) or _fail(f"Cannot resolve: {args.ping}")
        rtts = []
        for i in range(1, args.count + 1):
            res = ping_host(ip, timeout_ms=args.timeout, retries=args.retries,
                            use_arp=False, use_tcp=not args.no_tcp)
            status = "UP" if res["alive"] else "DOWN"
            rtt    = f"{res['rtt']:.1f}ms" if res.get("rtt") else "timeout"
            print(f"[{i:>2}] {status}  {rtt}")
            if res.get("rtt"):
                rtts.append(res["rtt"])
            if i < args.count:
                time.sleep(1)
        if rtts:
            print(
                f"min={min(rtts):.1f}ms  "
                f"avg={statistics.mean(rtts):.1f}ms  "
                f"max={max(rtts):.1f}ms"
            )

    elif args.monitor:
        ip  = _resolve(args.monitor) or _fail(f"Cannot resolve: {args.monitor}")
        seq = up = dn = 0
        try:
            while True:
                seq += 1
                res  = ping_host(ip, timeout_ms=args.timeout, retries=args.retries,
                                 use_arp=False, use_tcp=not args.no_tcp)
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
        ip   = _resolve(args.trace) or _fail(f"Cannot resolve: {args.trace}")
        hops = _traceroute(ip)
        for h in hops:
            rtt = f"{h['rtt']:.1f}ms" if h.get("rtt") else "*"
            print(f"  {h['hop']:>3}  {h['ip']:<18}  {rtt:<10}  {h.get('hostname','')}")

    else:
        p.print_help()

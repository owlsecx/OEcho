from __future__ import annotations

import csv
import json
import statistics
from datetime import datetime
from pathlib import Path

from .colour_design_system import _ok
from .identity_constants import DEV, REPORT_DIR, SITE, TOOL, VERSION

def _make_report_path(fmt: str) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return REPORT_DIR / f"oecho_{stamp}.{fmt}"


def _report_txt(ips, results, elapsed, ts,
                threads, timeout_ms, retries) -> Path:
    out  = _make_report_path("txt")
    st   = {
        "alive": len(results),
        "total": len(ips),
    }
    rtts = [r["rtt"] for r in results if r.get("rtt")]

    lines = [
        f"{TOOL} {VERSION}  ·  {DEV}  ·  {SITE}",
        "=" * 66,
        f"Started   : {ts}",
        f"Total IPs : {len(ips):,}",
        f"Live      : {st['alive']:,}",
        f"Elapsed   : {elapsed:.2f}s",
        f"Rate      : {len(ips)/elapsed:.0f} hosts/s" if elapsed else "",
        f"Threads   : {threads}",
        f"Timeout   : {timeout_ms}ms",
        f"Retries   : {retries}",
        "=" * 66,
        "",
    ]

    if rtts:
        lines += [
            "── RTT STATISTICS " + "─" * 47,
            f"  Min: {min(rtts):.1f}ms  "
            f"Max: {max(rtts):.1f}ms  "
            f"Avg: {statistics.mean(rtts):.1f}ms  "
            f"Med: {statistics.median(rtts):.1f}ms",
            "",
        ]

    lines += ["── LIVE HOSTS " + "─" * 51, ""]

    for r in results:
        rtt_s = f"  {r['rtt']:.1f}ms" if r.get("rtt") else ""
        hn_s  = f"  [{r['hostname']}]" if r.get("hostname") else ""
        os_s  = f"  OS≈{r['os_hint']}" if r.get("os_hint") else ""
        ttl_s = f"  TTL={r['ttl']}" if r.get("ttl") else ""
        lines.append(f"  {r['ip']:<18}{rtt_s}{ttl_s}{os_s}{hn_s}")

    lines += [
        "",
        f"  Total live: {st['alive']:,} / {st['total']:,}",
        "",
        "─" * 66,
        f"{TOOL}  ·  {DEV}  ·  {SITE}",
    ]

    out.write_text("\n".join(lines), encoding="utf-8")
    _ok(f"TXT report  → {out}")
    return out


def _report_json(ips, results, elapsed, ts,
                 threads, timeout_ms, retries) -> Path:
    out  = _make_report_path("json")
    rtts = [r["rtt"] for r in results if r.get("rtt")]
    data = {
        "meta": {
            "tool":       TOOL,
            "version":    VERSION,
            "developer":  DEV,
            "site":       SITE,
            "started":    ts,
            "elapsed_s":  round(elapsed, 3),
            "total_ips":  len(ips),
            "live_count": len(results),
            "threads":    threads,
            "timeout_ms": timeout_ms,
            "retries":    retries,
        },
        "rtt_stats": {
            "min": round(min(rtts), 2) if rtts else None,
            "max": round(max(rtts), 2) if rtts else None,
            "avg": round(statistics.mean(rtts), 2) if rtts else None,
            "med": round(statistics.median(rtts), 2) if rtts else None,
        },
        "live_hosts": results,
    }
    out.write_text(
        json.dumps(data, indent=2, default=str),
        encoding="utf-8",
    )
    _ok(f"JSON report → {out}")
    return out


def _report_csv(results) -> Path:
    out = _make_report_path("csv")
    fields = ["ip", "rtt", "ttl", "os_hint", "hostname", "method", "retries"]
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(results)
    _ok(f"CSV report  → {out}")
    return out


def _save_reports(ips, results, elapsed, ts,
                  threads, timeout_ms, retries,
                  formats=("txt",)):
    saved = []
    if "txt"  in formats:
        saved.append(_report_txt(ips, results, elapsed, ts,
                                  threads, timeout_ms, retries))
    if "json" in formats:
        saved.append(_report_json(ips, results, elapsed, ts,
                                   threads, timeout_ms, retries))
    if "csv"  in formats:
        saved.append(_report_csv(results))
    return saved

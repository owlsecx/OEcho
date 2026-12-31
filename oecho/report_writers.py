from __future__ import annotations

import csv
import html
import ipaddress
import json
import statistics
from datetime import datetime
from pathlib import Path

from .colour_design_system import _ok
from .compare import scanned_networks
from .htmlkit import html_bars, html_page, html_search, html_table, html_tiles
from .identity_constants import DEV, REPORT_DIR, SITE, TOOL, VERSION

# --output: one exact report file instead of a new one in the reports folder
OUTPUT_FILE: dict = {"path": None}


def _make_report_path(fmt: str) -> Path:
    if OUTPUT_FILE["path"]:
        OUTPUT_FILE["path"].parent.mkdir(parents=True, exist_ok=True)
        return OUTPUT_FILE["path"]
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path, n = REPORT_DIR / f"oecho_{stamp}.{fmt}", 2
    while path.exists():
        path, n = REPORT_DIR / f"oecho_{stamp}_{n}.{fmt}", n + 1
    return path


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
        mac_s = f"  {r['mac']}" + (f" {r['vendor']}" if r.get("vendor") else "") if r.get("mac") else ""
        lines.append(f"  {r['ip']:<18}{rtt_s}{ttl_s}{os_s}{hn_s}{mac_s}")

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
            "scanned":    scanned_networks(ips),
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
    fields = ["ip", "rtt", "ttl", "os_hint", "hostname", "method", "retries", "mac", "vendor"]
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(results)
    _ok(f"CSV report  → {out}")
    return out


def _address_span(ips) -> str:
    """'10.0.0.1 – 10.0.0.254 (254 addresses)' for the report heading."""
    parts = []
    for version in (4, 6):
        found = sorted((ipaddress.ip_address(i.split("%")[0]) for i in set(ips)
                        if ipaddress.ip_address(i.split("%")[0]).version == version))
        if len(found) == 1:
            parts.append(str(found[0]))
        elif found:
            parts.append(f"{found[0]} – {found[-1]} ({len(found):,} addresses)")
    return ", ".join(parts)


def _report_html(ips, results, elapsed, ts,
                 threads, timeout_ms, retries) -> Path:
    """One self-contained page with the hosts, their cards and answer times."""
    out  = _make_report_path("html")
    rtts = [r["rtt"] for r in results if r.get("rtt")]
    silent = [r for r in results if r["method"] not in ("raw-icmp", "subprocess")]
    body = html_tiles([
        ("Up", len(results), f"of {len(ips):,} addresses"),
        ("Ignore ping", len(silent), "found by TCP or ARP"),
        ("Median answer", f"{statistics.median(rtts):.1f} ms" if rtts else "—", "round trip"),
        ("Slowest", f"{max(rtts):.1f} ms" if rtts else "—", "round trip"),
        ("Elapsed", f"{elapsed:.1f}s", f"{threads} threads")])
    for title, key in (("Vendors", "vendor"), ("Systems (guessed from the TTL)", "os_hint")):
        groups = {}
        for r in results:
            if r.get(key):
                groups[r[key]] = groups.get(r[key], 0) + 1
        if groups:
            body += html_bars(title, sorted(groups.items(), key=lambda x: (-x[1], x[0]))[:12])
    body += "<h2>Hosts</h2>" + html_search("Filter by address, name, vendor…") + html_table(
        ["Address", "Host name", "Answer (ms)", "TTL", "System", "MAC", "Vendor", "Found by"],
        [[(html.escape(r["ip"]), "n"), r.get("hostname") or "", r["rtt"] if r.get("rtt") else "",
          r.get("ttl") or "", r.get("os_hint") or "", (html.escape(r.get("mac") or ""), "n"),
          r.get("vendor") or "", r["method"]] for r in results], find=True)
    out.write_text(html_page(
        TOOL, VERSION, f"{DEV} · {SITE}", "host discovery",
        [("Started", ts), ("Swept", _address_span(ips))], body,
        "a host that does not answer is not proven to be off"), encoding="utf-8")
    _ok(f"HTML report → {out}")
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
    if "html" in formats:
        saved.append(_report_html(ips, results, elapsed, ts,
                                  threads, timeout_ms, retries))
    return saved

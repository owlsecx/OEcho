<h1 align="center">🦉 OEcho</h1>

<p align="center"><b>ICMP Host Discovery & Ping Sweep</b><br/>
CIDR sweeps · ranges · latency stats · TTL OS hint · ARP · traceroute · monitor</p>

<p align="center">
  <img src="https://img.shields.io/badge/Platform-Linux-0a0a0a?style=flat-square&labelColor=b30000"/>
  <img src="https://img.shields.io/badge/Category-ORecon-0a0a0a?style=flat-square&labelColor=b30000"/>
  <img src="https://img.shields.io/badge/License-GPL--3.0--only-0a0a0a?style=flat-square&labelColor=b30000"/>
  <img src="https://img.shields.io/badge/Python-3.8%2B-0a0a0a?style=flat-square&labelColor=b30000"/>
  <img src="https://img.shields.io/badge/Deps-stdlib%20only-0a0a0a?style=flat-square&labelColor=b30000"/>
  <img src="https://img.shields.io/badge/OwlSec-Toolkit-0a0a0a?style=flat-square&labelColor=b30000"/>
  <img src="https://img.shields.io/badge/Version-2.0.0-0a0a0a?style=flat-square&labelColor=b30000"/>
</p>

<p align="center">
  <a href="https://github.com/owlsecx/OEcho/releases/tag/v2.0.0"><b>⬇️ Download v2.0.0</b></a> ·
  <a href="https://owlsec.org"><b>owlsec.org</b></a>
</p>

---

> ⚠️ **AUTHORISED USE ONLY** — Run OEcho only against networks you own or have explicit permission to test. TTL-based OS detection is a heuristic, not proof, and no response does not mean offline: some firewalls simply drop ICMP. Unauthorised use is illegal.

---

## 📌 Overview

> 🔓 **OEcho is fully open source.** The complete source code is published in this
> repository under the GNU GPL-3.0. Nothing is hidden: read it, build it, audit it.

OEcho is a multi-threaded ICMP host-discovery and ping-sweep tool. Point it at a
CIDR, an IP range, a single host, or a file of targets and it tells you what is
alive, how fast it answers, and — where it can — what it probably is.

It leans on raw ICMP when run as root, falls back to the system `ping` binary
otherwise, and quietly tries a TCP connect-ping when ICMP is filtered, so a
firewall dropping echo requests doesn't make a live host look dead. It is
**standard-library only** — no `pip install`, nothing to vendor.

---

## 💭 Why I built this

I kept reaching for `nmap -sn` or a one-liner `for` loop every time I needed a
quick "who's up on this subnet?" — and then wanting more than either gave me:
real latency percentiles, a TTL guess at the OS, a sane fallback when ICMP was
filtered, and clean reports I could hand off. So I wrote OEcho to be the tool I
actually wanted during recon: it works without root, degrades gracefully instead
of lying to me when echo is blocked, and never needs a single `pip install` on a
fresh box. The offline sandbox came from being burned once by a sweep tool that
behaved differently than I expected on a client network — now I can self-test the
logic with zero packets on the wire before I trust it with real ones.

---

## ✨ Features

- **Flexible targets** — CIDR (`192.168.1.0/24`), ranges (`10.0.0.1-10.0.0.50`),
  single hosts, or a host file, with comma-separated CIDR/IP excludes.
- **Multi-threaded sweep** — tunable thread pool (default 150, up to 512) with
  configurable timeout and retries.
- **Smart ping dispatch** — raw ICMP fast path (root), portable subprocess
  fallback, ARP-ping on the local LAN (root, needs `arping`), and TCP connect-ping when ICMP is blocked.
- **Latency insight** — per-host RTT plus p50 / p90 / p99 percentiles across the sweep.
- **MAC address and vendor** of every host on the local network. Vendors come from the lists
  that Linux packages install (`ieee-data`, `nmap`, `arp-scan` or `wireshark`).
- **Finds hosts that ignore ping** — by TCP, or because their card answered the ARP request.
- **IPv6** — addresses, small networks and ranges, and every IPv6 host on the local link.
- **Changes** — compare two sweeps or keep watching: new hosts, hosts that are gone, and
  addresses that suddenly answer from another network card.
- **Fingerprinting** — TTL → OS heuristic and reverse-DNS hostname resolution.
- **Traceroute** — path discovery with per-hop RTT and hostnames.
- **Continuous monitor** — up/down watch with jitter and uptime counters.
- **Reports** — HTML (one self-contained page), TXT, CSV, JSON and JSONL.
- **Offline sandbox** — `--sandbox` runs a self-test with no network at all.
- **Two front-ends** — an interactive menu and a scriptable CLI.

---

## ⚙️ Requirements

- **Linux**
- Prebuilt binary: no Python needed
- From source: Python 3.8+ (standard library only)

---

## 📥 Install / Download

**Prebuilt Linux x86-64 binary** — download `OEcho` from the
[v2.0.0 release](https://github.com/owlsecx/OEcho/releases/tag/v2.0.0):

```bash
chmod +x OEcho
./OEcho --help
```

**From source:**

```bash
git clone https://github.com/owlsecx/OEcho.git
cd OEcho
python3 -m oecho --help        # run in place
pip install .                  # or install the `OEcho` command
```

---

## 🚀 Usage

```bash
OEcho                              # interactive menu
# Sweep a /24 with 200 threads, write JSON
OEcho --sweep 192.168.1.0/24 --threads 200 --json

# Sweep a range, skip a subnet, resolve hostnames
OEcho --sweep 10.0.0.1-10.0.0.254 --exclude 10.0.0.0/28 --rdns

# One report file, format from its name
OEcho --sweep 192.168.1.0/24 -o network.html

# What changed since the last sweep (exit code 3: new host or replaced card)
OEcho --sweep 192.168.1.0/24 -o monday.json
OEcho --sweep 192.168.1.0/24 --baseline monday.json
OEcho --compare monday.json friday.json -o changes.html

# Sweep every 5 minutes and show only changes
OEcho --sweep 192.168.1.0/24 --watch 300

# Every IPv6 host on the local link
OEcho --ipv6-lan eth0

# Multi-packet ping of a single host
OEcho --ping 192.168.1.1 --count 10

# Continuous up/down monitor
OEcho --monitor 8.8.8.8 --interval 5

# Traceroute
OEcho --trace 8.8.8.8

# Offline self-test (no network used)
OEcho --sandbox
OEcho --version            # print version and exit
```

ICMP and ARP operations need root/sudo on Linux. Without it, OEcho falls back
to the subprocess and TCP paths automatically.

`--help` lists every option.

---

## 🗂️ Project layout

A Python package (`oecho/`):

```
LICENSE
README.md
pyproject.toml
.gitignore
OEcho.desktop
oecho/
oecho/__init__.py
oecho/__main__.py
oecho/banner.py
oecho/cli_non_interactive_mode.py
oecho/colour_design_system.py
oecho/compare.py
oecho/export.py
oecho/help.py
oecho/htmlkit.py
oecho/identity_constants.py
oecho/input_helpers.py
oecho/ip_target_helpers.py
oecho/logsetup.py
oecho/main_menu.py
oecho/neighbours.py
oecho/report_writers.py
oecho/subprocess_ping_portable_fallback.py
oecho/sweep_engine.py
oecho/sweep_summary_display.py
oecho/traceroute.py
oecho/traceroute_offer.py
oecho/ttl_os_heuristic.py
oecho/unified_ping_dispatcher.py
```

---

## 🔍 Transparency

OEcho is fully open source: the complete code is in this repository, so you can read
exactly what it does. **No telemetry, no analytics, no licence check-in.** It uses only the Python standard library.
Verify it yourself — read the source.

Release signing, GPL compliance and vulnerability reporting:
[**TRUST.md**](https://github.com/owlsecx/owl-os/blob/main/TRUST.md)

---

## 🤝 Feedback and security

Report suspected vulnerabilities privately to **team@owlsec.org**. See the [security policy](https://github.com/owlsecx/owl-os/blob/main/SECURITY.md).

For non-security bugs and suggestions, [open an issue](https://github.com/owlsecx/OEcho/issues). Pull requests are welcome.

---

## 📦 Part of OwlSec Toolkit

This tool is part of the [OwlSec collection](https://github.com/owlsecx/owl-os#tools) of 313 open-source tools. [Owl OS 1.0 Security Core](https://owlsec.org) includes 275+ original tools and 100+ industry-standard tools.

🔗 [owlsec.org](https://owlsec.org)

---

## ©️ License

© 2026 Khaled.s.Haddad / Owlsec LLC

Released under the [GNU General Public License v3.0 only](LICENSE) (SPDX: `GPL-3.0-only`).

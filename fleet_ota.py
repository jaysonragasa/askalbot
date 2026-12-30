"""Auto-Discover Fleet OTA Uploader for AskalBot ESP32-S3 Robots.

Usage:
  python fleet_ota.py                       # Auto-discover ALL online AskalBots on LAN, build once, OTA flash all
  python fleet_ota.py --list                # Only scan & list online AskalBots (no build/flash)
  python fleet_ota.py 192.168.1.42          # Build once & flash specific IP(s)
  python fleet_ota.py --nobuild 192.168.1.42
"""

import json
import os
import socket
import subprocess
import sys
import time

DISCOVERY_PORT = 4210
PIO_ENV = "esp32-s3-fh4r2-ota"
FLEET_CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".askal_fleet_cache.json")


def _load_known_ips():
    try:
        with open(FLEET_CACHE_PATH, "r") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [str(ip) for ip in data if ip]
    except Exception:
        pass
    return []


def _save_known_ips(ips):
    try:
        merged = sorted(set(_load_known_ips()) | set(ips))
        with open(FLEET_CACHE_PATH, "w") as f:
            json.dump(merged, f)
    except Exception:
        pass


def find_pio():
    candidates = [
        os.path.join(os.path.expanduser("~"), ".platformio", "penv", "Scripts", "pio.exe"),
        os.path.join(os.path.expanduser("~"), ".platformio", "penv", "Scripts", "platformio.exe"),
        "pio",
        "platformio",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return "pio"


def discover_bots(timeout_sec=2.0):
    """Send ASKAL_DISCOVER UDP probes on port 4210 and collect all responding robots."""
    found = {}  # ip -> dict(name, id, mode, armed)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.settimeout(0.25)
    try:
        sock.bind(("", 0))
    except Exception:
        pass

    probe = b"ASKAL_DISCOVER"
    known_ips = _load_known_ips()
    end_t = time.time() + timeout_sec
    last_probe = 0.0

    try:
        while time.time() < end_t:
            now = time.time()
            if now - last_probe >= 0.45:
                last_probe = now
                try:
                    sock.sendto(probe, ("255.255.255.255", DISCOVERY_PORT))
                except Exception:
                    pass
                # Also unicast-probe previously seen robot IPs (far more reliable than Wi-Fi broadcast!)
                for kip in known_ips:
                    try:
                        sock.sendto(probe, (kip, DISCOVERY_PORT))
                    except Exception:
                        pass
                # Also probe local /24 subnet broadcast if detectable
                try:
                    local_ip = socket.gethostbyname(socket.gethostname())
                    parts = local_ip.split(".")
                    if len(parts) == 4 and parts[0] != "127":
                        bcast = f"{parts[0]}.{parts[1]}.{parts[2]}.255"
                        if bcast != "255.255.255.255":
                            sock.sendto(probe, (bcast, DISCOVERY_PORT))
                except Exception:
                    pass

            try:
                data, addr = sock.recvfrom(1024)
            except socket.timeout:
                continue
            except Exception:
                break

            ip = addr[0]
            try:
                msg = json.loads(data.decode("utf-8", errors="ignore"))
            except Exception:
                continue
            if msg.get("app") == "askalbot":
                found[ip] = {
                    "ip": ip,
                    "id": msg.get("id", "????"),
                    "name": msg.get("name", f"ASKAL-{msg.get('id', '????')}"),
                    "mode": msg.get("mode", "?"),
                    "armed": bool(msg.get("armed", False)),
                }
    finally:
        sock.close()

    if found:
        _save_known_ips(list(found.keys()))
    return [found[ip] for ip in sorted(found.keys(), key=lambda s: [int(x) for x in s.split(".") if x.isdigit()])]


def main():
    args = sys.argv[1:]
    list_only = False
    no_build = False
    explicit_ips = []

    for a in args:
        al = a.lower()
        if al in ("--list", "-l", "list", "scan"):
            list_only = True
        elif al in ("--nobuild", "-n"):
            no_build = True
        elif al in ("all", "fleet"):
            pass
        else:
            explicit_ips.append(a)

    pio = find_pio()

    if explicit_ips:
        targets = [{"ip": ip, "name": ip, "id": "-", "mode": "-", "armed": False} for ip in explicit_ips]
        print(f"[*] Target IP(s): {', '.join(explicit_ips)}")
    else:
        print(f"[*] Scanning LAN (UDP {DISCOVERY_PORT}) for online AskalBots...")
        targets = discover_bots(timeout_sec=2.2)
        if not targets:
            print("[!] No AskalBots responded to UDP discovery.")
            return 1
        print(f"[*] Found {len(targets)} online AskalBot(s):")
        for t in targets:
            arm_str = "ARMED" if t["armed"] else "DISARMED"
            print(f"    - {t['name']:12s} @ {t['ip']:15s}  [{t['mode']} / {arm_str}]")

    if list_only:
        return 0

    # 1. Build firmware ONCE
    if not no_build:
        print(f"\n[*] Building firmware once ({PIO_ENV})...")
        res = subprocess.run([pio, "run", "-e", PIO_ENV])
        if res.returncode != 0:
            print("[!] Firmware build failed — aborting OTA.")
            return res.returncode

    # 2. Flash every target using -t nobuild -t upload --upload-port <ip> (1 auto-retry on transient port error)
    results = []
    for idx, t in enumerate(targets, 1):
        ip = t["ip"]
        label = t["name"] if t["name"] != ip else ip
        ok = False
        for attempt in (1, 2):
            tag = "" if attempt == 1 else " (retry)"
            print(f"\n[*] [{idx}/{len(targets)}] OTA Flashing {label} ({ip}){tag}...")
            res = subprocess.run([
                pio, "run", "-e", PIO_ENV,
                "-t", "nobuild", "-t", "upload",
                "--upload-port", ip,
            ])
            if res.returncode == 0:
                ok = True
                break
            if attempt == 1:
                print(f"[!] Transient OTA error on {ip} — retrying once...")
                time.sleep(1.0)
        results.append((label, ip, ok))

    print("\n================ FLEET OTA SUMMARY ================")
    all_ok = True
    for label, ip, ok in results:
        status = "OK" if ok else "FAILED"
        if not ok:
            all_ok = False
        print(f"  {label:14s} ({ip:15s}) : {status}")
    print("===================================================")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())

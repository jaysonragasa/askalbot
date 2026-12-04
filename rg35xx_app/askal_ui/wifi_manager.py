"""Anbernic RG35XX H (muOS) Wi-Fi STA <-> Outdoor AP (ASKAL-CTRL) manager."""

import os
import time
import threading
import subprocess

AP_SSID = "ASKAL-CTRL"
AP_PASS = "askalbot123"
AP_IP = "192.168.50.1"
AP_WPA_CONF = "/tmp/askal_ap_wpa.conf"
AP_DHCP_CONF = "/tmp/askal_ap_udhcpd.conf"
AP_LEASE_FILE = "/tmp/askal_ap_udhcpd.leases"


class WifiManager:
    """Manages switching wlan0 cleanly between muOS Home Wi-Fi (STA) and Outdoor AP."""

    def __init__(self):
        self.lock = threading.Lock()
        self.mode = "STA"       # "STA" (Home Wi-Fi) or "AP" (ASKAL-CTRL)
        self.ssid = ""
        self.ip = "0.0.0.0"
        self.busy = False
        self.status_text = "Home Wi-Fi (SSH & OTA Ready)"
        self._last_poll = 0.0
        self.refresh_async(force=True)

    def _run(self, cmd, timeout=6.0):
        try:
            res = subprocess.run(
                cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout
            )
            return res.returncode, res.stdout.decode("utf-8", errors="replace").strip()
        except Exception:
            return -1, ""

    def refresh_sync(self):
        rc_iw, out_iw = self._run("iw dev wlan0 info 2>/dev/null", timeout=2.0)
        rc_ip, out_ip = self._run("ip -4 addr show wlan0 2>/dev/null", timeout=2.0)

        mode = "STA"
        ssid = ""
        if rc_iw == 0 and out_iw:
            for line in out_iw.splitlines():
                ls = line.strip()
                if ls.startswith("type "):
                    if "AP" in ls.upper():
                        mode = "AP"
                    else:
                        mode = "STA"
                elif ls.startswith("ssid "):
                    ssid = ls[5:].strip()

        ip_addr = "0.0.0.0"
        if rc_ip == 0 and out_ip:
            for line in out_ip.splitlines():
                ls = line.strip()
                if ls.startswith("inet "):
                    ip_addr = ls.split()[1].split("/")[0]
                    break

        with self.lock:
            self.mode = mode
            self.ssid = ssid or (AP_SSID if mode == "AP" else "Not Connected")
            self.ip = ip_addr
            if not self.busy:
                if mode == "AP":
                    self.status_text = f"OUTDOOR AP ACTIVE ({AP_SSID} @ {ip_addr})"
                elif ip_addr != "0.0.0.0":
                    self.status_text = f"HOME WIFI ({self.ssid} @ {ip_addr})"
                else:
                    self.status_text = "Wi-Fi Disconnected"

    def refresh_async(self, force=False):
        now = time.time()
        if not force and (now - self._last_poll) < 3.0:
            return
        self._last_poll = now
        threading.Thread(target=self.refresh_sync, daemon=True).start()

    def _write_ap_configs(self):
        wpa_txt = (
            "ctrl_interface=/var/run/wpa_supplicant\n"
            "ap_scan=2\n"
            "network={\n"
            f'    ssid="{AP_SSID}"\n'
            "    mode=2\n"
            "    frequency=2437\n"
            "    key_mgmt=WPA-PSK\n"
            f'    psk="{AP_PASS}"\n'
            "}\n"
        )
        dhcp_txt = (
            "start 192.168.50.10\n"
            "end 192.168.50.50\n"
            "interface wlan0\n"
            f"lease_file {AP_LEASE_FILE}\n"
            "opt subnet 255.255.255.0\n"
            f"opt router {AP_IP}\n"
            f"opt dns {AP_IP}\n"
            "opt lease 86400\n"
        )
        with open(AP_WPA_CONF, "w") as f:
            f.write(wpa_txt)
        with open(AP_DHCP_CONF, "w") as f:
            f.write(dhcp_txt)
        if not os.path.exists(AP_LEASE_FILE):
            with open(AP_LEASE_FILE, "wb"):
                pass

    def switch_to_ap_async(self, robot_client, on_done=None):
        with self.lock:
            if self.busy:
                return
            self.busy = True
            self.status_text = "Telling robots -> Starting ASKAL-CTRL AP..."

        def _task():
            try:
                # 1. Tell currently bound robots to switch to ASKAL-CTRL!
                if robot_client is not None:
                    robot_client.send_wifi_handoff("ap")
                time.sleep(0.35)

                # 2. Bring up wlan0 in AP mode using built-in wpa_supplicant + udhcpd
                self._write_ap_configs()
                cmds = [
                    "killall -q udhcpd dhcpcd wpa_supplicant 2>/dev/null || true",
                    "sleep 0.3",
                    "ip addr flush dev wlan0",
                    "ip link set dev wlan0 up",
                    f"ip addr add {AP_IP}/24 dev wlan0",
                    "ip route replace 255.255.255.255 dev wlan0",
                    f"wpa_supplicant -B -i wlan0 -c {AP_WPA_CONF} -D nl80211",
                    "sleep 0.6",
                    f"udhcpd {AP_DHCP_CONF}",
                ]
                self._run(" && ".join(cmds), timeout=10.0)
                time.sleep(0.8)
                with self.lock:
                    self.busy = False
                self.refresh_sync()
                if robot_client is not None:
                    robot_client.send_discovery_probe()
                if on_done:
                    on_done(True, f"OUTDOOR AP ON: {AP_SSID} ({AP_IP})")
            except Exception as exc:
                with self.lock:
                    self.busy = False
                    self.status_text = f"AP Error: {exc}"
                if on_done:
                    on_done(False, f"AP Failed: {exc}")

        threading.Thread(target=_task, daemon=True).start()

    def switch_to_home_async(self, robot_client, on_done=None):
        with self.lock:
            if self.busy:
                return
            self.busy = True
            self.status_text = "Telling robots -> Restoring Home Wi-Fi..."

        def _task():
            try:
                # 1. Tell connected robots to rejoin Home Wi-Fi!
                if robot_client is not None:
                    robot_client.send_wifi_handoff("home")
                time.sleep(0.35)

                # 2. Tear down AP and invoke official muOS Home Wi-Fi reconnect
                self._run("killall -q udhcpd wpa_supplicant dhcpcd 2>/dev/null || true", timeout=4.0)
                self._run("ip addr flush dev wlan0 2>/dev/null || true", timeout=3.0)
                self._run("/opt/muos/script/system/network.sh connect", timeout=18.0)
                time.sleep(0.8)
                with self.lock:
                    self.busy = False
                self.refresh_sync()
                if robot_client is not None:
                    robot_client.send_discovery_probe()
                if on_done:
                    on_done(True, f"HOME WIFI RESTORED ({self.ip})")
            except Exception as exc:
                with self.lock:
                    self.busy = False
                    self.status_text = f"Wi-Fi Error: {exc}"
                if on_done:
                    on_done(False, f"Restore Failed: {exc}")

        threading.Thread(target=_task, daemon=True).start()

    def restore_home_if_ap_sync(self, robot_client=None):
        """Safety net called on clean app exit so SSH on Home Wi-Fi always comes back."""
        with self.lock:
            is_ap = (self.mode == "AP")
        if not is_ap:
            return
        if robot_client is not None:
            robot_client.send_wifi_handoff("home")
            time.sleep(0.25)
        self._run("killall -q udhcpd wpa_supplicant dhcpcd 2>/dev/null || true", timeout=3.0)
        self._run("ip addr flush dev wlan0 2>/dev/null || true", timeout=2.0)
        self._run("/opt/muos/script/system/network.sh connect >/dev/null 2>&1 &", timeout=3.0)

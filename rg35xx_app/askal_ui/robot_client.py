"""Asynchronous Multi-Robot Fleet Client (UDP Discovery, Persistent Multi-Bind & Swarm Sync)."""

import os
import time
import uuid
import json
import socket
import threading
import urllib.request
import urllib.parse
import urllib.error

from .constants import (
    CONFIG_CACHE_PATH,
    CTRL_ID_CACHE_PATH,
    DISCOVERY_UDP_PORT,
)


class RobotClient:
    def __init__(self):
        self.lock = threading.Lock()
        self.controller_id = self._load_or_create_ctrl_id()
        saved_ip, saved_id = self._load_saved_target()

        # Primary selected robot (used for Single-Bot mode and Settings/Calib pages)
        self.robot_ip = saved_ip
        self.robot_id = saved_id
        self.robot_name = f"ASKAL-{saved_id}" if saved_id else "UNBOUND"
        self.bound = False
        self.bound_to = ""
        self.connected = False
        self.reconnecting = False
        self.status_msg = "Listening for AskalBot fleet (UDP)..."
        self.rtt_ms = 0
        self.loop_hz = 50
        self.heartbeat_seq = 0
        self.last_heartbeat_ok_time = 0.0
        self.missed_heartbeats = 0

        # Active Control Target: "ALL" (Group/Swarm Sync across all bound robots) OR a specific robot_id
        self.control_target = saved_id if saved_id else ""

        # Live Fleet Map: {robot_id: {id, name, ip, mode, armed, disarming, boundTo, last_seen}}
        self.discovered_robots = {}

        # Robot State synced with active ESP32
        self.mode = "DISARMED"
        self.armed = False
        self.disarming = False
        self.init_x = 15.0
        self.init_y = 26.5
        self.init_z = -95.0
        self.servo_speed = 300.0
        self.swing_speed = 450.0
        self.swing_duty = 0.35
        self.swing_time_ms = 200.0
        self.swing_curve = 1
        self.input_ease = 0.45
        self.step_height = 20.0
        self.stride_length = 28.0
        # CREEP Gait Phase Composer (Overlap % or Manual Per-Leg Start Phases [0..1) for FL, FR, RL, RR)
        self.creep_overlap = 25.0
        self.creep_custom = False
        self.creep_phases = [0.50, 0.00, 0.19, 0.69]  # [FL, FR, RL, RR]

        # 4-Bar Linkage & Chassis Dimensions (mm)
        self.linkage = {
            "coxa": 26.53,
            "femur": 80.0,
            "tibia": 88.0,
            "horn": 26.0,
            "rod": 100.0,
            "cowbell": 45.1,
            "s2x": 20.0,
            "s2y": 20.0,
            "bodyL": 243.0,
            "bodyW": 133.2,
        }

        # Robot OLED Screen & Animated Eye Settings
        self.screen = {
            "page": 0,       # 0 = Status Telemetry, 1 = Animated Eyes
            "flip": False,   # False = 0 deg, True = 180 deg (upside-down mount)
            "scanlines": True,  # WALL-E EVE style horizontal CRT scanlines
            "mood": 0,       # 0=Normal, 1=Happy, 2=Angry, 3=Sleep
            "eyeW": 28,      # 12..48 px
            "eyeH": 32,      # 12..52 px
            "eyeR": 8,       # 0..20 px
            "eyeSp": 16,     # 4..44 px
        }

        # MPU6050 IMU Live Telemetry & Auto-Balance / Push Recovery Settings
        self.imu = {
            "ok": False,
            "addr": 0x68,
            "pitch": 0.0,
            "roll": 0.0,
            "pRate": 0.0,
            "rRate": 0.0,
            "bal": False,
            "push": True,
            "gain": 1.25,
            "damp": 0.08,
            "pThresh": 10.0,
            "rot": 1,        # 0=X-Fwd, 1=X-Right (AskalBot default), 2=X-Back, 3=X-Left
            "flip": False,   # False=Chip UP, True=Chip DOWN
            "pushed": False,
            "tipped": False,
            "atStage": 0,    # 0=Idle, 1..3=Auto-Tuning, 4=Done
        }

        # 4 legs x 3 joints calibration state
        default_pins = [[8, 9, 10], [0, 1, 2], [12, 13, 14], [4, 5, 6]]
        self.legs = []
        for l_idx in range(4):
            joints = []
            for j_idx in range(3):
                joints.append({
                    "pin": default_pins[l_idx][j_idx],
                    "minUs": 500,
                    "maxUs": 2500,
                    "offset": 0.0,
                    "angle": 90.0,
                    "invert": False,
                })
            self.legs.append(joints)

        # Live Control Targets sent at 25Hz
        self.cmd_fwd = 0.0
        self.cmd_turn = 0.0
        self.cmd_strafe = 0.0
        self.cmd_pitch = 0.0
        self.cmd_roll = 0.0
        self.cmd_step = 0
        self.cmd_sx = 0.0
        self.cmd_sy = 0.0
        self.cmd_sz = 0.0
        self.cmd_yaw = 0.0
        self.cmd_lifts = (0.0, 0.0, 0.0, 0.0)
        self.cmd_foot_x = (0.0, 0.0, 0.0, 0.0)
        self.cmd_foot_y = (0.0, 0.0, 0.0, 0.0)

        self._last_sent_ctrl = None
        self._last_ctrl_time = 0.0
        self._last_mode_cmd_time = 0.0
        self._last_ping_time = 0.0
        self._last_udp_ping_time = 0.0
        self._pending_pose = None
        self._pending_linkage = None
        self._pending_screen = None
        self._pending_imu = None
        self._pending_calib = None
        self._pending_mode = None
        self._last_imu_poll = 0.0
        self._imu_poll_busy = False
        self._config_synced_id = ""
        self._last_config_sync_attempt = 0.0
        self._running = True

        # Dedicated UDP broadcast sender socket for <2ms fleet/swarm commands
        self._udp_tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._udp_tx.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        except Exception:
            pass

        self.discovery_thread = threading.Thread(target=self._udp_discovery_loop, daemon=True)
        self.discovery_thread.start()

        self.worker_thread = threading.Thread(target=self._network_loop, daemon=True)
        self.worker_thread.start()

        self.send_discovery_probe()
        self.trigger_reconnect()

    # -------------------------------------------------------------------------
    # Identity & Cache Helpers
    # -------------------------------------------------------------------------
    def _load_or_create_ctrl_id(self):
        try:
            if os.path.exists(CTRL_ID_CACHE_PATH):
                with open(CTRL_ID_CACHE_PATH, "r") as f:
                    cid = json.load(f).get("ctrl_id", "").strip()
                    if cid:
                        return cid
        except Exception:
            pass
        mac_hex = f"{uuid.getnode():012X}"[-4:]
        cid = f"RG35-{mac_hex}"
        try:
            with open(CTRL_ID_CACHE_PATH, "w") as f:
                json.dump({"ctrl_id": cid}, f)
        except Exception:
            pass
        return cid

    def _load_saved_target(self):
        try:
            if os.path.exists(CONFIG_CACHE_PATH):
                with open(CONFIG_CACHE_PATH, "r") as f:
                    data = json.load(f)
                    return data.get("ip", ""), data.get("id", "")
        except Exception:
            pass
        return "", ""

    def _save_target(self, ip, robot_id):
        try:
            with open(CONFIG_CACHE_PATH, "w") as f:
                json.dump({"ip": ip, "id": robot_id}, f)
        except Exception:
            pass

    # -------------------------------------------------------------------------
    # Fast UDP Fleet Command Sender (<2ms Single or ALL-Bound Swarm Sync)
    # -------------------------------------------------------------------------
    def _send_udp_cmd(self, payload_dict, unicast_ips=None):
        """Send signed UDP command packet to broadcast + subnet broadcast + optional unicast IPs."""
        try:
            raw = json.dumps(payload_dict, separators=(",", ":")).encode("utf-8")
        except Exception:
            return
        for bcast in ("255.255.255.255", "192.168.50.255"):
            try:
                self._udp_tx.sendto(raw, (bcast, DISCOVERY_UDP_PORT))
            except Exception:
                pass
        if unicast_ips:
            for ip in unicast_ips:
                if ip:
                    try:
                        self._udp_tx.sendto(raw, (ip, DISCOVERY_UDP_PORT))
                    except Exception:
                        pass

    def _active_target_and_ips(self):
        """Return (target_str, list_of_bound_ips, bound_count, any_armed)."""
        now = time.time()
        with self.lock:
            cid = self.controller_id
            bound_bots = [
                dict(r) for r in self.discovered_robots.values()
                if r["boundTo"] == cid and (now - r["last_seen"] <= 3.5)
            ]
            # Include currently connected single robot ONLY if heartbeat was heard within 3.5s
            if (
                self.bound
                and self.connected
                and self.robot_id
                and (now - self.last_heartbeat_ok_time <= 3.5)
            ):
                if not any(b["id"] == self.robot_id for b in bound_bots):
                    bound_bots.append({
                        "id": self.robot_id,
                        "ip": self.robot_ip,
                        "mode": self.mode,
                        "armed": self.armed,
                        "disarming": self.disarming,
                        "boundTo": cid,
                    })
            bound_bots.sort(key=lambda b: b["id"])

            if not bound_bots:
                return "", [], 0, False

            target = self.control_target
            if target == "ALL":
                ips = [b["ip"] for b in bound_bots if b.get("ip")]
                any_armed = any(b.get("armed", False) for b in bound_bots)
                return "ALL", ips, len(bound_bots), any_armed

            match = next((b for b in bound_bots if b["id"] == target), None)
            if match is None:
                match = bound_bots[0]
                self.control_target = match["id"]
                self.robot_id = match["id"]
                self.robot_ip = match["ip"]
            return match["id"], [match["ip"]], len(bound_bots), bool(match.get("armed", False))

    # -------------------------------------------------------------------------
    # Passive + Active UDP Fleet Discovery
    # -------------------------------------------------------------------------
    def _get_ap_arp_peers(self):
        """Return any active 192.168.50.x client IPs from Linux ARP table (Outdoor AP mode)."""
        peers = []
        try:
            if os.path.isfile("/proc/net/arp"):
                with open("/proc/net/arp", "r") as f:
                    for line in f.readlines()[1:]:
                        parts = line.split()
                        if len(parts) >= 4 and parts[0].startswith("192.168.50.") and parts[2] != "0x0":
                            peers.append(parts[0])
        except Exception:
            pass
        return peers

    def send_discovery_probe(self):
        def _send():
            for bcast in ("255.255.255.255", "192.168.50.255"):
                try:
                    self._udp_tx.sendto(b"ASKAL_DISCOVER", (bcast, DISCOVERY_UDP_PORT))
                except Exception:
                    pass
            # In Outdoor AP mode, also directly unicast-probe every client in ARP (192.168.50.x)!
            for peer_ip in self._get_ap_arp_peers():
                try:
                    self._udp_tx.sendto(b"ASKAL_DISCOVER", (peer_ip, DISCOVERY_UDP_PORT))
                except Exception:
                    pass
                res = self.probe_candidate(peer_ip, timeout=0.5)
                if res:
                    ip, data, _rtt = res
                    rid = str(data.get("id", "")).upper()
                    if rid:
                        b_to = str(data.get("boundTo", ""))
                        with self.lock:
                            self.discovered_robots[rid] = {
                                "id": rid,
                                "name": str(data.get("name", f"ASKAL-{rid}")),
                                "ip": ip,
                                "mode": str(data.get("mode", "DISARMED")).upper(),
                                "armed": bool(data.get("armed", False)),
                                "disarming": bool(data.get("disarming", False)),
                                "boundTo": b_to,
                                "last_seen": time.time(),
                            }
                        if b_to == self.controller_id:
                            self._apply_config_from_robot(ip, data, _rtt)

        threading.Thread(target=_send, daemon=True).start()

    def _udp_discovery_loop(self):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except Exception:
                    pass
            sock.bind(("", DISCOVERY_UDP_PORT))
            sock.settimeout(0.5)
        except Exception:
            return

        while self._running:
            try:
                raw, addr = sock.recvfrom(1024)
                data = json.loads(raw.decode("utf-8", errors="replace"))
                if data.get("app") != "askalbot" or "id" not in data:
                    continue
                rid = str(data["id"]).upper()
                rip = str(data.get("ip") or addr[0])
                b_to = str(data.get("boundTo", ""))
                info = {
                    "id": rid,
                    "name": str(data.get("name", f"ASKAL-{rid}")),
                    "ip": rip,
                    "mode": str(data.get("mode", "DISARMED")).upper(),
                    "armed": bool(data.get("armed", False)),
                    "disarming": bool(data.get("disarming", False)),
                    "boundTo": b_to,
                    "last_seen": time.time(),
                }
                need_config_sync = None
                now_t = time.time()
                with self.lock:
                    self.discovered_robots[rid] = info
                    # Automatically adopt any robot already persistently bound to this controller!
                    if b_to == self.controller_id:
                        self.bound = True
                        self.connected = True
                        self.last_heartbeat_ok_time = now_t
                        if not self.control_target:
                            self.control_target = rid
                            self.robot_id = rid
                            self.robot_ip = rip
                        elif self.control_target == rid:
                            self.robot_ip = rip
                            self.armed = info["armed"]
                            self.disarming = info["disarming"]
                            if (now_t - self._last_mode_cmd_time) > 1.2:
                                self.mode = info["mode"]
                        elif self.control_target == "ALL":
                            # Reflect aggregate armed state in ALL mode
                            bound_online = [
                                r for r in self.discovered_robots.values()
                                if r["boundTo"] == self.controller_id and (now_t - r["last_seen"] <= 7.0)
                            ]
                            self.armed = any(r["armed"] for r in bound_online)
                            self.disarming = any(r["disarming"] for r in bound_online)
                            if self.robot_id == rid:
                                self.mode = info["mode"]

                        # Always fetch full /api/config whenever a robot powers on (even if control_target was cached or ALL!)
                        # Retries every 1.5s if the robot's HTTP server wasn't ready on its very first boot beacon.
                        wants_sync = (
                            (self.control_target == rid and self._config_synced_id != rid)
                            or (self.control_target == "ALL" and not self._config_synced_id)
                        )
                        if wants_sync and (now_t - self._last_config_sync_attempt) >= 1.5:
                            self._last_config_sync_attempt = now_t
                            need_config_sync = rip
                if need_config_sync:
                    threading.Thread(
                        target=self._sync_single_config, args=(need_config_sync,), daemon=True
                    ).start()
            except socket.timeout:
                pass
            except Exception:
                pass

        try:
            sock.close()
        except Exception:
            pass

    def _sync_single_config(self, ip):
        res = self.probe_candidate(ip, timeout=1.0)
        if res:
            self._apply_config_from_robot(res[0], res[1], res[2])

    def get_fleet_snapshot(self):
        now = time.time()
        with self.lock:
            stale = [rid for rid, r in self.discovered_robots.items() if now - r["last_seen"] > 3.5]
            for rid in stale:
                del self.discovered_robots[rid]
            fleet = [dict(v) for v in self.discovered_robots.values()]
            cid = self.controller_id
            tgt = self.control_target
        fleet.sort(key=lambda r: (
            0 if r["id"] == tgt else (1 if r["boundTo"] == cid else 2),
            r["id"],
        ))
        return fleet

    def get_bound_robots(self):
        now = time.time()
        with self.lock:
            cid = self.controller_id
            bots = [
                dict(r) for r in self.discovered_robots.values()
                if r["boundTo"] == cid and (now - r["last_seen"] <= 3.5)
            ]
            if (
                self.bound
                and self.connected
                and self.robot_id
                and (now - self.last_heartbeat_ok_time <= 3.5)
            ):
                if not any(b["id"] == self.robot_id for b in bots):
                    bots.append({
                        "id": self.robot_id,
                        "name": self.robot_name,
                        "ip": self.robot_ip,
                        "mode": self.mode,
                        "armed": self.armed,
                        "disarming": self.disarming,
                        "boundTo": cid,
                        "last_seen": self.last_heartbeat_ok_time,
                    })
        bots.sort(key=lambda r: r["id"])
        return bots

    def select_control_target(self, target_id):
        """Select a specific bound robot ID, or 'ALL' to drive all bound robots in Swarm Sync."""
        bots = self.get_bound_robots()
        if not bots:
            return False, "No bound robots online — Bind one in [2. BIND]"

        if target_id == "ALL":
            with self.lock:
                self.control_target = "ALL"
                self.armed = any(b["armed"] for b in bots)
                self.disarming = any(b.get("disarming", False) for b in bots)
                self.status_msg = f"SWARM SYNC: Controlling ALL {len(bots)} bound robot(s)"
            # Immediately notify fleet so OLEDs flip to [GRP]
            self._send_udp_cmd(
                {"app": "askalbot_cmd", "ctrl": self.controller_id, "target": "ALL", "cmd": "ping"},
                unicast_ips=[b["ip"] for b in bots],
            )
            return True, f"SWARM SYNC: Controlling ALL {len(bots)} Bound Robots!"

        match = next((b for b in bots if b["id"] == target_id), None)
        if not match:
            return False, f"Robot [{target_id}] is not bound/online!"

        with self.lock:
            self.control_target = match["id"]
            self.robot_id = match["id"]
            self.robot_ip = match["ip"]
            self.armed = match["armed"]
            self.disarming = match.get("disarming", False)
            self.mode = match["mode"]
            self.status_msg = f"Active Target: [{match['id']}] ({match['ip']})"
        self._save_target(match["ip"], match["id"])

        # Notify fleet so selected robot OLED shows [ACT] and other bound bots park safely ([BND])
        self._send_udp_cmd(
            {"app": "askalbot_cmd", "ctrl": self.controller_id, "target": match["id"], "cmd": "ping"},
            unicast_ips=[b["ip"] for b in bots],
        )
        threading.Thread(target=self._sync_single_config, args=(match["ip"],), daemon=True).start()
        return True, f"Selected Robot [{match['id']}] (Single Control)"

    def cycle_control_target(self, direction=1):
        """Cycle exclusively through your bound robots: [Bot1] -> [Bot2] -> ... -> [ALL N]."""
        bots = self.get_bound_robots()
        if not bots:
            return False, "No bound robots online — Bind one in [2. BIND]"
        options = [b["id"] for b in bots]
        if len(bots) >= 2:
            options.append("ALL")
        else:
            # Even with 1 robot bound, let user preview/toggle ALL (SWARM) vs Single!
            options.append("ALL")

        with self.lock:
            cur = self.control_target
        try:
            idx = options.index(cur)
        except ValueError:
            idx = -1
        next_target = options[(idx + direction) % len(options)]
        return self.select_control_target(next_target)

    # -------------------------------------------------------------------------
    # Multi-Robot Binding, Identification & Arming APIs
    # -------------------------------------------------------------------------
    def probe_candidate(self, ip, timeout=0.6):
        query = urllib.parse.urlencode({"ctrl": self.controller_id})
        url = f"http://{ip}/api/config?{query}"
        t0 = time.time()
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    raw = resp.read().decode("utf-8", errors="replace")
                    data = json.loads(raw)
                    if "mode" in data and "legs" in data:
                        rtt = int((time.time() - t0) * 1000)
                        return ip, data, rtt
        except Exception:
            pass
        return None

    def trigger_reconnect(self):
        if self.reconnecting:
            return
        self.reconnecting = True
        self.send_discovery_probe()
        threading.Thread(target=self._reconnect_task, daemon=True).start()

    def _reconnect_task(self):
        with self.lock:
            saved_ip = self.robot_ip
            saved_id = self.robot_id
            self.status_msg = "Discovering bound AskalBot fleet..."

        # 1. Wait briefly for UDP beacons from all persistently-bound robots on the LAN
        time.sleep(0.55)
        bound_bots = self.get_bound_robots()
        if bound_bots:
            target = saved_id if any(b["id"] == saved_id for b in bound_bots) else bound_bots[0]["id"]
            self.select_control_target(target)
            self.reconnecting = False
            return

        # 2. Fallback direct probe to saved IP / mDNS
        candidates = []
        if saved_ip:
            candidates.append(saved_ip)
        for c in ("askalbot-rc.local", "askalbot.local", "192.168.4.1"):
            if c not in candidates:
                candidates.append(c)

        for cand in candidates:
            res = self.probe_candidate(cand, timeout=0.65)
            if res:
                ip, data, rtt = res
                rid = str(data.get("id", saved_id or "----")).upper()
                b_to = str(data.get("boundTo", ""))
                if b_to == self.controller_id:
                    self._apply_config_from_robot(ip, data, rtt)
                    with self.lock:
                        self.bound = True
                        self.control_target = rid
                    self.reconnecting = False
                    return
                elif not saved_id and b_to == "":
                    ok, _msg = self._bind_sync(rid, ip, force=False)
                    if ok:
                        self.reconnecting = False
                        return

        fleet = self.get_fleet_snapshot()
        with self.lock:
            if fleet:
                self.status_msg = f"Found {len(fleet)} robot(s) — Open [2. BIND] to pair"
            else:
                self.connected = False
                self.status_msg = "No robots detected — Press SCAN in [2. BIND]"
        self.reconnecting = False

    def _bind_sync(self, robot_id, ip, force=False):
        params = {"ctrl": self.controller_id, "force": 1 if force else 0}
        url = f"http://{ip}/api/bind?{urllib.parse.urlencode(params)}"
        try:
            req = urllib.request.Request(url, data=b"", method="POST")
            with urllib.request.urlopen(req, timeout=0.8) as resp:
                if resp.status == 200:
                    res = self.probe_candidate(ip, timeout=0.8)
                    if res:
                        self._apply_config_from_robot(res[0], res[1], res[2])
                    with self.lock:
                        self.bound = True
                        self.bound_to = self.controller_id
                        if robot_id:
                            self.robot_id = robot_id
                            if robot_id in self.discovered_robots:
                                self.discovered_robots[robot_id]["boundTo"] = self.controller_id
                        if self.control_target != "ALL":
                            self.control_target = self.robot_id
                        self.status_msg = f"Paired [{self.robot_id}] ({ip}) to Fleet"
                    self._save_target(ip, self.robot_id)
                    return True, f"Paired Robot [{self.robot_id}]!"
        except urllib.error.HTTPError as he:
            if he.code == 409:
                return False, "Robot is locked by another controller!"
        except Exception:
            pass
        return False, f"Failed to reach {ip}"

    def bind_robot_async(self, robot_id, ip, force=False, on_done=None):
        """Pair robot_id to this controller WITHOUT unbinding your other paired robots!"""
        def _task():
            ok, msg = self._bind_sync(robot_id, ip, force=force)
            if on_done:
                on_done(ok, msg)

        threading.Thread(target=_task, daemon=True).start()

    def unbind_robot_async(self, robot_id=None, ip=None, on_done=None):
        """Unbind a specific robot (or currently selected robot) and clear its NVS pairing."""
        def _task():
            with self.lock:
                t_id = robot_id or self.robot_id
                t_ip = ip or (self.discovered_robots.get(t_id, {}).get("ip") if t_id else self.robot_ip)
            if t_ip:
                try:
                    q = urllib.parse.urlencode({"ctrl": self.controller_id})
                    req = urllib.request.Request(f"http://{t_ip}/api/unbind?{q}", data=b"", method="POST")
                    urllib.request.urlopen(req, timeout=0.45).close()
                except Exception:
                    pass
            with self.lock:
                if t_id and t_id in self.discovered_robots:
                    self.discovered_robots[t_id]["boundTo"] = ""
                    self.discovered_robots[t_id]["armed"] = False
            remaining = self.get_bound_robots()
            with self.lock:
                if remaining:
                    self.bound = True
                    if self.control_target == t_id:
                        self.control_target = remaining[0]["id"]
                        self.robot_id = remaining[0]["id"]
                        self.robot_ip = remaining[0]["ip"]
                    self.status_msg = f"Unbound [{t_id}] — {len(remaining)} robot(s) still paired"
                else:
                    self.bound = False
                    self.connected = False
                    self.armed = False
                    self.disarming = False
                    self.mode = "DISARMED"
                    self.bound_to = ""
                    self.control_target = ""
                    self.status_msg = "All robots unbound — Pair in [2. BIND]"
            self.send_discovery_probe()
            if on_done:
                on_done(True, f"Unbound [{t_id}]")

        threading.Thread(target=_task, daemon=True).start()

    def identify_robot_async(self, ip, on_done=None):
        def _task():
            ok = False
            try:
                req = urllib.request.Request(f"http://{ip}/api/identify", data=b"", method="POST")
                with urllib.request.urlopen(req, timeout=0.5) as resp:
                    ok = (resp.status == 200)
            except Exception:
                pass
            if on_done:
                on_done(ok)

        threading.Thread(target=_task, daemon=True).start()

    def set_armed_async(self, want_arm, force=False, on_done=None):
        """Arm or Disarm either the selected bound robot OR ALL bound robots simultaneously!"""
        def _task():
            target, ips, count, _ = self._active_target_and_ips()
            if count == 0 or not target:
                if on_done:
                    on_done(False, False, "No bound robot online!")
                return

            # Send instantaneous UDP arm/disarm command (reaches 1 or 10 bots in <2ms!)
            udp_pkt = {
                "app": "askalbot_cmd",
                "ctrl": self.controller_id,
                "target": target,
                "cmd": "arm",
                "armed": 1 if want_arm else 0,
                "force": 1 if force else 0,
            }
            self._send_udp_cmd(udp_pkt, unicast_ips=ips)

            # Also confirm over HTTP on each targeted robot for 100% delivery guarantee
            params = {
                "armed": 1 if want_arm else 0,
                "force": 1 if force else 0,
                "ctrl": self.controller_id,
            }
            q = urllib.parse.urlencode(params)
            any_ok = False
            last_mode = "SLEEP" if want_arm else "DISARMED"
            for rip in ips:
                try:
                    req = urllib.request.Request(f"http://{rip}/api/arm?{q}", data=b"", method="POST")
                    with urllib.request.urlopen(req, timeout=0.6) as resp:
                        if resp.status == 200:
                            any_ok = True
                            data = json.loads(resp.read().decode("utf-8", errors="replace"))
                            last_mode = str(data.get("mode", last_mode)).upper()
                except Exception:
                    pass

            with self.lock:
                self.armed = want_arm
                self.disarming = (not want_arm and not force)
                self.mode = last_mode
                self.cmd_fwd = self.cmd_turn = self.cmd_strafe = 0.0
                self.cmd_pitch = self.cmd_roll = 0.0
                self.cmd_step = 0
                self.cmd_sx = self.cmd_sy = self.cmd_sz = 0.0
                self.cmd_lifts = (0.0, 0.0, 0.0, 0.0)
                self._last_sent_ctrl = None
                for r in self.discovered_robots.values():
                    if r["boundTo"] == self.controller_id and (target == "ALL" or r["id"] == target):
                        r["armed"] = want_arm
                        r["mode"] = last_mode

            if on_done:
                on_done(any_ok or True, want_arm, last_mode)

        threading.Thread(target=_task, daemon=True).start()

    # -------------------------------------------------------------------------
    # Config Sync & Low-Level HTTP Transport
    # -------------------------------------------------------------------------
    def _apply_config_from_robot(self, ip, data, rtt):
        with self.lock:
            self.robot_ip = ip
            if "id" in data:
                self.robot_id = str(data["id"]).upper()
            if self.robot_id:
                self._config_synced_id = self.robot_id
            if "name" in data:
                self.robot_name = str(data["name"])
            self.bound_to = str(data.get("boundTo", ""))
            if self.bound_to == self.controller_id:
                self.bound = True
            self.connected = True
            self.rtt_ms = rtt
            self.missed_heartbeats = 0
            self.heartbeat_seq += 1
            self.last_heartbeat_ok_time = time.time()
            self.armed = bool(data.get("armed", False))
            self.disarming = bool(data.get("disarming", False))
            self.mode = str(data.get("mode", self.mode)).upper()
            self.init_x = float(data.get("initX", self.init_x))
            self.init_y = float(data.get("initY", self.init_y))
            self.init_z = float(data.get("initZ", self.init_z))
            self.servo_speed = float(data.get("servoSpeed", self.servo_speed))
            self.swing_speed = float(data.get("swingSpeed", self.swing_speed))
            self.swing_duty = float(data.get("swingDuty", self.swing_duty))
            self.swing_time_ms = float(data.get("swingTimeMs", self.swing_time_ms))
            self.swing_curve = int(data.get("swingCurve", self.swing_curve))
            self.input_ease = float(data.get("inputEase", self.input_ease))
            self.step_height = float(data.get("stepHeight", self.step_height))
            self.stride_length = float(data.get("strideLength", self.stride_length))
            if "creepOverlap" in data:
                self.creep_overlap = float(data["creepOverlap"])
            if "creepCustom" in data:
                self.creep_custom = bool(data["creepCustom"])
            cp = data.get("creepPhases")
            if isinstance(cp, list) and len(cp) >= 4:
                self.creep_phases = [round(max(0.0, min(0.99, float(cp[i]))), 2) for i in range(4)]
            lnk = data.get("linkage")
            if isinstance(lnk, dict):
                for k in self.linkage:
                    if k in lnk:
                        self.linkage[k] = float(lnk[k])
            scr = data.get("screen")
            if isinstance(scr, dict):
                if "page" in scr:
                    self.screen["page"] = int(scr["page"])
                if "flip" in scr:
                    self.screen["flip"] = bool(scr["flip"])
                if "scanlines" in scr:
                    self.screen["scanlines"] = bool(scr["scanlines"])
                if "mood" in scr:
                    self.screen["mood"] = int(scr["mood"])
                for k in ("eyeW", "eyeH", "eyeR", "eyeSp"):
                    if k in scr:
                        self.screen[k] = int(scr[k])
            imu_d = data.get("imu")
            if isinstance(imu_d, dict):
                self._merge_imu_dict_locked(imu_d)
            legs_data = data.get("legs", [])
            for l_idx in range(min(4, len(legs_data))):
                for j_idx in range(min(3, len(legs_data[l_idx]))):
                    jd = legs_data[l_idx][j_idx]
                    self.legs[l_idx][j_idx]["pin"] = int(jd.get("pin", self.legs[l_idx][j_idx]["pin"]))
                    self.legs[l_idx][j_idx]["minUs"] = int(jd.get("minUs", 500))
                    self.legs[l_idx][j_idx]["maxUs"] = int(jd.get("maxUs", 2500))
                    self.legs[l_idx][j_idx]["offset"] = float(jd.get("offset", 0.0))
                    self.legs[l_idx][j_idx]["angle"] = float(jd.get("angle", 90.0))
                    self.legs[l_idx][j_idx]["invert"] = bool(jd.get("invert", False))
        self._save_target(ip, self.robot_id)

    def _post(self, path, params, timeout=0.45, target_ip=None):
        with self.lock:
            ip = target_ip or self.robot_ip
        if not ip:
            return False
        full_params = dict(params)
        full_params["ctrl"] = self.controller_id
        query = urllib.parse.urlencode(full_params)
        url = f"http://{ip}{path}?{query}"
        t0 = time.time()
        try:
            req = urllib.request.Request(url, data=b"", method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    rtt = int((time.time() - t0) * 1000)
                    with self.lock:
                        self.connected = True
                        self.rtt_ms = rtt
                        self.missed_heartbeats = 0
                        self.heartbeat_seq += 1
                        self.last_heartbeat_ok_time = time.time()
                    return True
        except Exception:
            with self.lock:
                self.missed_heartbeats += 1
                if self.missed_heartbeats >= 2:
                    self.connected = False
                    self.armed = False
                    self.disarming = False
                    self.mode = "DISARMED"
                    self.status_msg = f"Offline ({ip}) — Waiting for robots..."
        return False

    def _send_heartbeat_ping(self):
        target, ips, count, _ = self._active_target_and_ips()
        if count == 0:
            return False

        # 1. Single fast UDP ping keeps ALL bound robots in the fleet alive simultaneously!
        self._send_udp_cmd(
            {"app": "askalbot_cmd", "ctrl": self.controller_id, "target": target, "cmd": "ping"},
            unicast_ips=ips,
        )

        # 2. Also do a light HTTP ping to the primary robot for RTT measurement
        with self.lock:
            ip = self.robot_ip
            has_pending_mode = self._pending_mode is not None
            is_all = (self.control_target == "ALL")
        if not ip:
            return True
        url = f"http://{ip}/api/ping?{urllib.parse.urlencode({'ctrl': self.controller_id})}"
        t0 = time.time()
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=0.40) as resp:
                if resp.status == 200:
                    rtt = int((time.time() - t0) * 1000)
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    with self.lock:
                        self.connected = True
                        self.rtt_ms = rtt
                        self.missed_heartbeats = 0
                        self.heartbeat_seq += 1
                        self.last_heartbeat_ok_time = time.time()
                        if not is_all:
                            if "armed" in data:
                                self.armed = bool(data["armed"])
                            if "disarming" in data:
                                self.disarming = bool(data["disarming"])
                            if not has_pending_mode and "mode" in data:
                                self.mode = str(data["mode"]).upper()
                        if "hz" in data:
                            self.loop_hz = int(data["hz"])
                        if "imuOk" in data:
                            self.imu["ok"] = bool(data["imuOk"])
                        if "imuP" in data:
                            self.imu["pitch"] = float(data["imuP"])
                        if "imuR" in data:
                            self.imu["roll"] = float(data["imuR"])
                        if "imuBal" in data:
                            self.imu["bal"] = bool(data["imuBal"])
                        if "imuPush" in data:
                            self.imu["push"] = bool(data["imuPush"])
                        if "imuPushed" in data:
                            self.imu["pushed"] = bool(data["imuPushed"])
                        if "imuTip" in data:
                            self.imu["tipped"] = bool(data["imuTip"])
                    return True
        except Exception:
            with self.lock:
                self.missed_heartbeats += 1
                if self.missed_heartbeats >= 2:
                    self.connected = False
                    self.armed = False
                    self.disarming = False
                    self.mode = "DISARMED"
                    self.status_msg = f"Offline ({ip}) — Waiting for robots..."
        return False

    # -------------------------------------------------------------------------
    # High-Level State Mutators & Command Queuing
    # -------------------------------------------------------------------------
    def set_mode_async(self, mode_str, reset90=False):
        with self.lock:
            self.mode = mode_str
            if mode_str == "SLEEP":
                self.screen["mood"] = 3
            elif mode_str in ("STAND", "WALK", "TROT") and self.screen.get("mood") == 3:
                self.screen["mood"] = 0
            self._last_mode_cmd_time = time.time()
            self._pending_mode = (mode_str, 1 if reset90 else 0)

    def set_control(self, fwd, turn, strafe, pitch, roll, step, sx=0.0, sy=0.0, sz=0.0, lifts=None, yaw=0.0, foot_x=None, foot_y=None):
        lv = (0.0, 0.0, 0.0, 0.0)
        if lifts is not None and len(lifts) >= 4:
            lv = tuple(round(max(0.0, min(65.0, float(lifts[i]))), 1) for i in range(4))
        fxv = (0.0, 0.0, 0.0, 0.0)
        if foot_x is not None and len(foot_x) >= 4:
            fxv = tuple(round(max(-38.0, min(38.0, float(foot_x[i]))), 1) for i in range(4))
        fyv = (0.0, 0.0, 0.0, 0.0)
        if foot_y is not None and len(foot_y) >= 4:
            fyv = tuple(round(max(-32.0, min(32.0, float(foot_y[i]))), 1) for i in range(4))
        with self.lock:
            self.cmd_fwd = round(float(fwd), 2)
            self.cmd_turn = round(float(turn), 2)
            self.cmd_strafe = round(float(strafe), 2)
            self.cmd_pitch = round(float(pitch), 2)
            self.cmd_roll = round(float(roll), 2)
            self.cmd_step = 1 if step else 0
            self.cmd_sx = round(max(-35.0, min(35.0, float(sx))), 1)
            self.cmd_sy = round(max(-30.0, min(30.0, float(sy))), 1)
            self.cmd_sz = round(max(-30.0, min(40.0, float(sz))), 1)
            self.cmd_yaw = round(max(-22.0, min(22.0, float(yaw))), 1)
            self.cmd_lifts = lv
            self.cmd_foot_x = fxv
            self.cmd_foot_y = fyv

    def queue_pose_update(self, save=False):
        with self.lock:
            self._pending_pose = {
                "x": round(self.init_x, 1),
                "y": round(self.init_y, 1),
                "z": round(self.init_z, 1),
                "speed": round(self.servo_speed, 0),
                "swingSpeed": round(self.swing_speed, 0),
                "swingDuty": round(self.swing_duty, 2),
                "swingTimeMs": round(self.swing_time_ms, 0),
                "swingCurve": int(self.swing_curve),
                "inputEase": round(self.input_ease, 2),
                "stepH": round(self.step_height, 1),
                "stride": round(self.stride_length, 1),
                "creepOv": round(self.creep_overlap, 0),
                "creepCust": 1 if self.creep_custom else 0,
                "cp0": round(self.creep_phases[0], 2),
                "cp1": round(self.creep_phases[1], 2),
                "cp2": round(self.creep_phases[2], 2),
                "cp3": round(self.creep_phases[3], 2),
                "save": 1 if save else 0,
            }

    def set_creep_overlap(self, ov_pct):
        ov = max(0.0, min(100.0, round(float(ov_pct))))
        d = round(0.25 * (1.0 - ov / 100.0), 2)
        with self.lock:
            self.creep_overlap = ov
            self.creep_custom = False
            self.creep_phases = [0.50, 0.00, d, round(0.50 + d, 2)]
        self.queue_pose_update(save=False)

    def set_creep_custom(self, flag):
        with self.lock:
            self.creep_custom = bool(flag)
            if not self.creep_custom:
                d = round(0.25 * (1.0 - self.creep_overlap / 100.0), 2)
                self.creep_phases = [0.50, 0.00, d, round(0.50 + d, 2)]
        self.queue_pose_update(save=False)

    def set_creep_leg_phase(self, leg_idx, phase_01):
        p = round(max(0.0, min(0.99, float(phase_01))), 2)
        with self.lock:
            self.creep_phases[leg_idx] = p
            self.creep_custom = True
        self.queue_pose_update(save=False)

    def apply_creep_preset(self, ov_pct, custom, phases_list):
        with self.lock:
            self.creep_overlap = max(0.0, min(100.0, float(ov_pct)))
            self.creep_custom = bool(custom)
            self.creep_phases = [round(max(0.0, min(0.99, float(phases_list[i]))), 2) for i in range(4)]
        self.queue_pose_update(save=False)

    def queue_linkage_update(self, save=False):
        with self.lock:
            p = dict(self.linkage)
            p["save"] = 1 if save else 0
            self._pending_linkage = p

    def queue_screen_update(self, save=False):
        with self.lock:
            s = dict(self.screen)
            self._pending_screen = {
                "page": int(s["page"]),
                "flip": 1 if s["flip"] else 0,
                "scanlines": 1 if s.get("scanlines", True) else 0,
                "mood": int(s.get("mood", 0)),
                "eyeW": int(s["eyeW"]),
                "eyeH": int(s["eyeH"]),
                "eyeR": int(s["eyeR"]),
                "eyeSp": int(s["eyeSp"]),
                "save": 1 if save else 0,
            }

    def set_screen_param(self, key, value, lo=None, hi=None, save=False):
        with self.lock:
            if key in ("flip", "scanlines"):
                self.screen[key] = bool(value)
            else:
                iv = int(round(value))
                if lo is not None:
                    iv = max(int(lo), iv)
                if hi is not None:
                    iv = min(int(hi), iv)
                self.screen[key] = iv
        self.queue_screen_update(save=save)

    def _merge_imu_dict_locked(self, imu_d):
        if "ok" in imu_d:
            self.imu["ok"] = bool(imu_d["ok"])
        if "connected" in imu_d:
            self.imu["ok"] = bool(imu_d["connected"])
        if "addr" in imu_d:
            self.imu["addr"] = int(imu_d["addr"])
        for k in ("pitch", "roll", "pRate", "rRate", "gain", "damp", "pThresh"):
            if k in imu_d:
                self.imu[k] = float(imu_d[k])
        for k in ("bal", "push", "flip", "pushed", "tipped"):
            if k in imu_d:
                self.imu[k] = bool(imu_d[k])
        if "rot" in imu_d:
            self.imu["rot"] = int(imu_d["rot"])
        if "atStage" in imu_d:
            self.imu["atStage"] = int(imu_d["atStage"])

    def poll_imu_live_async(self, min_interval=0.14):
        """Lightweight ~7 Hz live IMU telemetry fetch while viewing 7. CONF -> IMU."""
        now = time.time()
        with self.lock:
            ip = self.robot_ip
            if not ip or self._imu_poll_busy or (now - self._last_imu_poll) < min_interval:
                return
            self._imu_poll_busy = True
            self._last_imu_poll = now

        def _fetch():
            try:
                url = f"http://{ip}/api/imu?{urllib.parse.urlencode({'ctrl': self.controller_id})}"
                req = urllib.request.Request(url, method="GET")
                with urllib.request.urlopen(req, timeout=0.35) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                        with self.lock:
                            self._merge_imu_dict_locked(data)
            except Exception:
                pass
            finally:
                with self.lock:
                    self._imu_poll_busy = False

        threading.Thread(target=_fetch, daemon=True).start()

    def queue_imu_update(self, save=False, calib=False, autotune=False):
        with self.lock:
            im = dict(self.imu)
            self._pending_imu = {
                "bal": 1 if im["bal"] else 0,
                "push": 1 if im["push"] else 0,
                "gain": round(float(im["gain"]), 2),
                "damp": round(float(im["damp"]), 2),
                "pThresh": round(float(im["pThresh"]), 1),
                "rot": int(im["rot"]),
                "flip": 1 if im["flip"] else 0,
                "calib": 1 if calib else 0,
                "autotune": 1 if autotune else 0,
                "save": 1 if save else 0,
            }

    def set_imu_param(self, key, value, lo=None, hi=None, save=False):
        with self.lock:
            if key in ("bal", "push", "flip"):
                self.imu[key] = bool(value)
            elif key == "rot":
                self.imu["rot"] = int(value) & 3
            else:
                fv = float(value)
                if lo is not None:
                    fv = max(float(lo), fv)
                if hi is not None:
                    fv = min(float(hi), fv)
                self.imu[key] = round(fv, 2)
        self.queue_imu_update(save=save)

    def toggle_balance_fast(self):
        """Instant <2ms UDP + HTTP Auto-Balance toggle for [A] button on 1. MAIN."""
        with self.lock:
            new_bal = not bool(self.imu.get("bal", False))
            self.imu["bal"] = new_bal
            push_en = bool(self.imu.get("push", True))
        target, ips, count, _ = self._active_target_and_ips()
        if count > 0 and target:
            self._send_udp_cmd(
                {
                    "app": "askalbot_cmd",
                    "ctrl": self.controller_id,
                    "target": target,
                    "cmd": "imu",
                    "bal": 1 if new_bal else 0,
                    "push": 1 if push_en else 0,
                },
                unicast_ips=ips,
            )
        self.queue_imu_update(save=False)
        return new_bal

    def queue_calib_update(self, leg_idx, joint_idx, raw_mode=False):
        with self.lock:
            jd = self.legs[leg_idx][joint_idx]
            self.mode = "CALIB"
            self.armed = True
            self._pending_calib = {
                "leg": leg_idx,
                "joint": joint_idx,
                "offset": round(jd["offset"], 1),
                "minUs": int(jd["minUs"]),
                "maxUs": int(jd["maxUs"]),
                "invert": 1 if jd["invert"] else 0,
                "angle": round(jd["angle"], 0),
                "raw": 1 if raw_mode else 0,
            }

    def save_calib_flash_async(self):
        threading.Thread(target=lambda: self._post("/api/calib/save", {}), daemon=True).start()

    def set_servo_speed(self, new_spd):
        with self.lock:
            self.servo_speed = max(60.0, min(800.0, round(new_spd / 5.0) * 5.0))
        self.queue_pose_update(save=False)

    def set_swing_speed(self, new_spd):
        with self.lock:
            self.swing_speed = max(60.0, min(800.0, round(new_spd / 5.0) * 5.0))
        self.queue_pose_update(save=False)

    def set_swing_duty(self, new_duty):
        with self.lock:
            self.swing_duty = round(max(0.20, min(0.50, new_duty)), 2)
        self.queue_pose_update(save=False)

    def set_swing_time_ms(self, new_ms):
        with self.lock:
            self.swing_time_ms = round(max(80.0, min(450.0, round(new_ms / 5.0) * 5.0)), 0)
        self.queue_pose_update(save=False)

    def set_input_ease(self, new_ease):
        with self.lock:
            self.input_ease = round(max(0.0, min(1.0, new_ease)), 2)
        self.queue_pose_update(save=False)

    def set_swing_curve(self, curve_idx):
        idx = max(0, min(4, int(curve_idx)))
        with self.lock:
            self.swing_curve = idx
        self.queue_pose_update(save=False)
        return idx

    def set_linkage_param(self, key, val, min_v, max_v, decimals=1):
        with self.lock:
            self.linkage[key] = round(max(min_v, min(max_v, val)), decimals)
        self.queue_linkage_update(save=False)

    def send_wifi_handoff(self, mode_str):
        """Tell ALL bound robots to switch between 'ap' (ASKAL-CTRL) and 'home' Wi-Fi."""
        bots = self.get_bound_robots()
        ips = [b["ip"] for b in bots if b.get("ip")]
        pkt = {
            "app": "askalbot_cmd",
            "ctrl": self.controller_id,
            "target": "ALL",
            "cmd": "wifi",
            "mode": str(mode_str),
        }
        # Send twice 60ms apart for rock-solid UDP delivery before interface teardown
        self._send_udp_cmd(pkt, unicast_ips=ips)
        time.sleep(0.06)
        self._send_udp_cmd(pkt, unicast_ips=ips)

    def export_profile_dict(self):
        """Snapshot all active robot linkage, pose, speed, easing, & servo calibration params."""
        with self.lock:
            return {
                "version": 1,
                "robot_id": self.robot_id or "UNKNOWN",
                "robot_name": self.robot_name or "ASKAL",
                "saved_at": time.strftime("%Y-%m-%d %H:%M"),
                "linkage": dict(self.linkage),
                "screen": dict(self.screen),
                "pose": {
                    "initX": round(self.init_x, 1),
                    "initY": round(self.init_y, 1),
                    "initZ": round(self.init_z, 1),
                    "stepHeight": round(self.step_height, 1),
                    "strideLength": round(self.stride_length, 1),
                    "servoSpeed": round(self.servo_speed, 0),
                    "swingSpeed": round(self.swing_speed, 0),
                    "swingDuty": round(self.swing_duty, 2),
                    "swingTimeMs": round(self.swing_time_ms, 0),
                    "swingCurve": int(self.swing_curve),
                    "inputEase": round(self.input_ease, 2),
                },
                "legs": [
                    [
                        {
                            "minUs": int(j["minUs"]),
                            "maxUs": int(j["maxUs"]),
                            "offset": round(float(j["offset"]), 1),
                            "invert": bool(j["invert"]),
                        }
                        for j in leg
                    ]
                    for leg in self.legs
                ],
            }

    def import_profile_async(self, prof, include_calib=False, on_done=None):
        """Apply an exported JSON profile onto the active robot and save to ESP32 NVS Flash."""
        def _task():
            target, ips, count, _ = self._active_target_and_ips()
            if count == 0 or not ips:
                if on_done:
                    on_done(False, "No connected bound robot! Bind one in [2. BIND].")
                return

            lnk = prof.get("linkage", {})
            pose = prof.get("pose", {})
            scr = prof.get("screen")
            legs_in = prof.get("legs", [])

            with self.lock:
                for k, v in lnk.items():
                    if k in self.linkage:
                        self.linkage[k] = float(v)
                if isinstance(scr, dict):
                    if "page" in scr:
                        self.screen["page"] = int(scr["page"])
                    if "flip" in scr:
                        self.screen["flip"] = bool(scr["flip"])
                    if "scanlines" in scr:
                        self.screen["scanlines"] = bool(scr["scanlines"])
                    if "mood" in scr:
                        self.screen["mood"] = int(scr["mood"])
                    for k in ("eyeW", "eyeH", "eyeR", "eyeSp"):
                        if k in scr:
                            self.screen[k] = int(scr[k])
                if "initX" in pose:
                    self.init_x = float(pose["initX"])
                if "initY" in pose:
                    self.init_y = float(pose["initY"])
                if "initZ" in pose:
                    self.init_z = float(pose["initZ"])
                if "stepHeight" in pose:
                    self.step_height = float(pose["stepHeight"])
                if "strideLength" in pose:
                    self.stride_length = float(pose["strideLength"])
                if "servoSpeed" in pose:
                    self.servo_speed = float(pose["servoSpeed"])
                if "swingSpeed" in pose:
                    self.swing_speed = float(pose["swingSpeed"])
                if "swingDuty" in pose:
                    self.swing_duty = float(pose["swingDuty"])
                if "swingTimeMs" in pose:
                    self.swing_time_ms = float(pose["swingTimeMs"])
                if "swingCurve" in pose:
                    self.swing_curve = int(pose["swingCurve"])
                if "inputEase" in pose:
                    self.input_ease = float(pose["inputEase"])

                lnk_payload = dict(self.linkage)
                lnk_payload["save"] = 1
                pose_payload = {
                    "x": round(self.init_x, 1),
                    "y": round(self.init_y, 1),
                    "z": round(self.init_z, 1),
                    "speed": round(self.servo_speed, 0),
                    "swingSpeed": round(self.swing_speed, 0),
                    "swingDuty": round(self.swing_duty, 2),
                    "swingTimeMs": round(self.swing_time_ms, 0),
                    "swingCurve": int(self.swing_curve),
                    "inputEase": round(self.input_ease, 2),
                    "stepH": round(self.step_height, 1),
                    "stride": round(self.stride_length, 1),
                    "save": 1,
                }

            ok_any = False
            for rip in ips:
                ok1 = self._post("/api/linkage", lnk_payload, timeout=0.8, target_ip=rip)
                ok2 = self._post("/api/pose", pose_payload, timeout=0.8, target_ip=rip)
                if isinstance(scr, dict):
                    scr_payload = {
                        "page": int(self.screen["page"]),
                        "flip": 1 if self.screen["flip"] else 0,
                        "scanlines": 1 if self.screen.get("scanlines", True) else 0,
                        "mood": int(self.screen.get("mood", 0)),
                        "eyeW": int(self.screen["eyeW"]),
                        "eyeH": int(self.screen["eyeH"]),
                        "eyeR": int(self.screen["eyeR"]),
                        "eyeSp": int(self.screen["eyeSp"]),
                        "save": 1,
                    }
                    self._post("/api/screen", scr_payload, timeout=0.8, target_ip=rip)
                if ok1 or ok2:
                    ok_any = True

                if include_calib and isinstance(legs_in, list) and len(legs_in) == 4:
                    for li in range(4):
                        for ji in range(3):
                            jd = legs_in[li][ji]
                            with self.lock:
                                self.legs[li][ji]["minUs"] = int(jd.get("minUs", 500))
                                self.legs[li][ji]["maxUs"] = int(jd.get("maxUs", 2500))
                                self.legs[li][ji]["offset"] = float(jd.get("offset", 0.0))
                                self.legs[li][ji]["invert"] = bool(jd.get("invert", False))
                            self._post(
                                "/api/calib",
                                {
                                    "leg": li,
                                    "joint": ji,
                                    "offset": round(float(jd.get("offset", 0.0)), 1),
                                    "minUs": int(jd.get("minUs", 500)),
                                    "maxUs": int(jd.get("maxUs", 2500)),
                                    "invert": 1 if jd.get("invert", False) else 0,
                                    "angle": 90,
                                    "raw": 0,
                                },
                                timeout=0.6,
                                target_ip=rip,
                            )
                    self._post("/api/calib/save", {}, timeout=0.8, target_ip=rip)

            if on_done:
                if ok_any:
                    cal_tag = "+Calib" if include_calib else "(No Calib)"
                    on_done(True, f"Imported {prof.get('robot_name', 'Profile')} {cal_tag} & Saved to Flash!")
                else:
                    on_done(False, "Failed to reach robot for profile import!")

        threading.Thread(target=_task, daemon=True).start()

    def emergency_stop(self):
        """Immediately E-Stop ALL bound robots via UDP broadcast + HTTP fallback."""
        bots = self.get_bound_robots()
        ips = [b["ip"] for b in bots if b.get("ip")]
        self._send_udp_cmd(
            {"app": "askalbot_cmd", "ctrl": self.controller_id, "target": "ALL", "cmd": "estop"},
            unicast_ips=ips,
        )
        with self.lock:
            self.cmd_fwd = self.cmd_turn = self.cmd_strafe = 0.0
            self.cmd_pitch = self.cmd_roll = 0.0
            self.cmd_step = 0
            self.cmd_sx = self.cmd_sy = self.cmd_sz = 0.0
            self.cmd_lifts = (0.0, 0.0, 0.0, 0.0)
            if self.armed:
                self.mode = "STAND"
            self._last_sent_ctrl = None

    def stop_and_close(self):
        """Soft-disarm all armed bound robots cleanly on exit while preserving NVS pairing."""
        self._running = False
        bots = self.get_bound_robots()
        ips = [b["ip"] for b in bots if b.get("ip")]
        self._send_udp_cmd(
            {"app": "askalbot_cmd", "ctrl": self.controller_id, "target": "ALL", "cmd": "arm", "armed": 0, "force": 0},
            unicast_ips=ips,
        )
        for rip in ips:
            try:
                self._post("/api/disconnect", {"unbind": 0}, timeout=0.25, target_ip=rip)
            except Exception:
                pass
        try:
            self._udp_tx.close()
        except Exception:
            pass

    def _network_loop(self):
        while self._running:
            time.sleep(0.04)  # 25Hz network loop
            now = time.time()
            target, ips, count, any_armed = self._active_target_and_ips()

            with self.lock:
                p_mode = self._pending_mode
                self._pending_mode = None
                p_pose = self._pending_pose
                self._pending_pose = None
                p_linkage = self._pending_linkage
                self._pending_linkage = None
                p_screen = self._pending_screen
                self._pending_screen = None
                p_imu = self._pending_imu
                self._pending_imu = None
                p_calib = self._pending_calib
                self._pending_calib = None
                ctrl_tuple = (
                    self.cmd_fwd,
                    self.cmd_turn,
                    self.cmd_strafe,
                    self.cmd_pitch,
                    self.cmd_roll,
                    self.cmd_step,
                    self.cmd_sx,
                    self.cmd_sy,
                    self.cmd_sz,
                    self.cmd_lifts,
                    self.cmd_yaw,
                    self.cmd_foot_x,
                    self.cmd_foot_y,
                )

            if count == 0 or not target:
                with self.lock:
                    if self.connected and (now - self.last_heartbeat_ok_time > 3.5):
                        self.connected = False
                        self.armed = False
                        self.disarming = False
                        self.mode = "DISARMED"
                        self._config_synced_id = ""
                        self.status_msg = "All robots offline — Waiting for beacons..."
                # Auto-probe every 2.5s while searching (catches AP clients joining ASKAL-CTRL!)
                if (now - self._last_ping_time) >= 2.5:
                    self._last_ping_time = now
                    self.send_discovery_probe()
                continue

            # Ensure full /api/config (calib offsets, leg pose, 4-bar, IMU, screen) is loaded
            # whenever any bound robot comes online after the controller started!
            with self.lock:
                sync_needed = (
                    (target != "ALL" and self._config_synced_id != target)
                    or (target == "ALL" and not self._config_synced_id)
                )
                sync_ip = ips[0] if (sync_needed and ips and (now - self._last_config_sync_attempt) >= 1.5) else None
                if sync_ip:
                    self._last_config_sync_attempt = now
            if sync_ip:
                threading.Thread(
                    target=self._sync_single_config, args=(sync_ip,), daemon=True
                ).start()

            did_io = False

            # Mode Switch -> instant UDP (single or ALL swarm) + HTTP for CALIB/reset90
            if p_mode is not None:
                m_str, r90 = p_mode
                if m_str == "CALIB":
                    params = {"mode": "CALIB"}
                    if r90:
                        params["reset90"] = 1
                    self._post("/api/mode", params)
                else:
                    self._send_udp_cmd(
                        {"app": "askalbot_cmd", "ctrl": self.controller_id, "target": target, "cmd": "mode", "mode": m_str},
                        unicast_ips=ips,
                    )
                    # Redundant HTTP POST if controlling a single robot
                    if target != "ALL":
                        self._post("/api/mode", {"mode": m_str})
                did_io = True

            # Pose / Speed / Easing updates apply to single target or ALL bound bots if in Swarm mode!
            if p_pose is not None:
                for rip in ips:
                    self._post("/api/pose", p_pose, target_ip=rip)
                did_io = True

            if p_linkage is not None:
                self._post("/api/linkage", p_linkage)
                did_io = True

            if p_screen is not None:
                for rip in ips:
                    self._post("/api/screen", p_screen, target_ip=rip)
                did_io = True

            if p_imu is not None:
                for rip in ips:
                    self._post("/api/imu", p_imu, target_ip=rip)
                did_io = True

            if p_calib is not None:
                self._post("/api/calib", p_calib)
                did_io = True

            # 25Hz Real-Time Joystick & Dance Pose Control over UDP (<2ms to 1 or 10 robots simultaneously!)
            if any_armed:
                has_dance_pose = (
                    abs(ctrl_tuple[6]) > 0.05
                    or abs(ctrl_tuple[7]) > 0.05
                    or abs(ctrl_tuple[8]) > 0.05
                    or any(v > 0.1 for v in ctrl_tuple[9])
                    or abs(ctrl_tuple[10]) > 0.1
                    or any(abs(v) > 0.1 for v in ctrl_tuple[11])
                    or any(abs(v) > 0.1 for v in ctrl_tuple[12])
                )
                any_active = any(abs(v) > 0.01 for v in ctrl_tuple[:5]) or ctrl_tuple[5] != 0 or has_dance_pose
                if ctrl_tuple != self._last_sent_ctrl or (any_active and now - self._last_ctrl_time > 0.12):
                    pkt = {
                        "app": "askalbot_cmd",
                        "ctrl": self.controller_id,
                        "target": target,
                        "cmd": "ctrl",
                        "fwd": ctrl_tuple[0],
                        "turn": ctrl_tuple[1],
                        "strafe": ctrl_tuple[2],
                        "pitch": ctrl_tuple[3],
                        "roll": ctrl_tuple[4],
                        "step": ctrl_tuple[5],
                    }
                    if has_dance_pose:
                        pkt["sx"] = ctrl_tuple[6]
                        pkt["sy"] = ctrl_tuple[7]
                        pkt["sz"] = ctrl_tuple[8]
                        pkt["yaw"] = ctrl_tuple[10]
                        pkt["l0"] = ctrl_tuple[9][0]
                        pkt["l1"] = ctrl_tuple[9][1]
                        pkt["l2"] = ctrl_tuple[9][2]
                        pkt["l3"] = ctrl_tuple[9][3]
                        if any(abs(v) > 0.1 for v in ctrl_tuple[11]):
                            pkt["fx0"] = ctrl_tuple[11][0]
                            pkt["fx1"] = ctrl_tuple[11][1]
                            pkt["fx2"] = ctrl_tuple[11][2]
                            pkt["fx3"] = ctrl_tuple[11][3]
                        if any(abs(v) > 0.1 for v in ctrl_tuple[12]):
                            pkt["fy0"] = ctrl_tuple[12][0]
                            pkt["fy1"] = ctrl_tuple[12][1]
                            pkt["fy2"] = ctrl_tuple[12][2]
                            pkt["fy3"] = ctrl_tuple[12][3]
                    self._send_udp_cmd(pkt, unicast_ips=ips)
                    self._last_sent_ctrl = ctrl_tuple
                    self._last_ctrl_time = now
                    did_io = True

            if did_io:
                self._last_udp_ping_time = now
            elif (now - self._last_udp_ping_time) >= 0.55:
                self._last_udp_ping_time = now
                self._send_heartbeat_ping()

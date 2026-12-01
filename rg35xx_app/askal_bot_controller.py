#!/usr/bin/env python3
"""
AskalBot 3DOF Robot Dog Controller for Anbernic RG35XX H (MustardOS / muOS)
Hardware-accelerated 640x480 SDL2 + SDL2_ttf application.

Controls:
- SELECT: Cycle Pages (1. MAIN HUD -> 2. STAND POSE -> 3. TRAVEL SPEED -> 4. CALIBRATION)
- F + START: Cleanly stop/disconnect robot and close application
- X: Emergency Stop (zeros all motion, disables March in Place, sets STAND mode)

Page 1 (MAIN HUD — Robot Controls Enabled):
- L1 = TROT (default), L2 = WALK, R2 = STAND, R1 = SLEEP
- Left Joystick: Forward/Backward (Y) + Turn or Strafe (X, selected by on-screen toggle)
- Right Joystick: Pitch Up/Down (Y) + Roll Left/Right (X)
- D-Pad Left/Right/Up/Down: Navigate Main Page toolbar buttons:
    1. L-STICK X MODE: [ TURN (CAR RADIUS) | STRAFE ]
    2. MARCH IN PLACE: [ OFF | ON ]
    3. [ RECONNECT ]
  Press START (or L3) on Page 1 to activate the D-Pad selected toolbar button.
- A, B, Y: Reserved on Page 1 for future features.

Pages 2, 3, 4 (Settings & Calibration — Robot Locomotion Disabled):
- Left Joystick: Moves Virtual Mouse Cursor across the 640x480 screen
- A Button: Mouse Left-Click / Hold to Drag sliders
- D-Pad Up/Down: Step through controls; D-Pad Left/Right (or Right Stick X): Adjust value
"""

import os
import sys
import time
import math
import json
import ctypes
import socket
import threading
import urllib.request
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

SCREEN_W = 640
SCREEN_H = 480

# Chassis dimensions (mm) for Car-Like Turning Radius R calculation display
BODY_LENGTH = 243.0
BODY_WIDTH = 133.2

CONFIG_CACHE_PATH = "/mnt/mmc/askalbot_last_ip.json"

# -----------------------------------------------------------------------------
# CTypes SDL2 & SDL2_ttf Bindings
# -----------------------------------------------------------------------------
sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")


class SDL_Color(ctypes.Structure):
    _fields_ = [
        ("r", ctypes.c_uint8),
        ("g", ctypes.c_uint8),
        ("b", ctypes.c_uint8),
        ("a", ctypes.c_uint8),
    ]


class SDL_Rect(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("w", ctypes.c_int),
        ("h", ctypes.c_int),
    ]


sdl.SDL_Init.argtypes = [ctypes.c_uint32]
sdl.SDL_Init.restype = ctypes.c_int
sdl.SDL_Quit.restype = None

sdl.SDL_CreateWindow.argtypes = [
    ctypes.c_char_p,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_uint32,
]
sdl.SDL_CreateWindow.restype = ctypes.c_void_p
sdl.SDL_DestroyWindow.argtypes = [ctypes.c_void_p]

sdl.SDL_CreateRenderer.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
sdl.SDL_CreateRenderer.restype = ctypes.c_void_p
sdl.SDL_DestroyRenderer.argtypes = [ctypes.c_void_p]

sdl.SDL_SetRenderDrawColor.argtypes = [
    ctypes.c_void_p,
    ctypes.c_uint8,
    ctypes.c_uint8,
    ctypes.c_uint8,
    ctypes.c_uint8,
]
sdl.SDL_SetRenderDrawBlendMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_RenderClear.argtypes = [ctypes.c_void_p]
sdl.SDL_RenderFillRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawLine.argtypes = [
    ctypes.c_void_p,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
]
sdl.SDL_RenderCopy.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(SDL_Rect),
]
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]

sdl.SDL_CreateTextureFromSurface.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.restype = ctypes.c_void_p
sdl.SDL_DestroyTexture.argtypes = [ctypes.c_void_p]
sdl.SDL_FreeSurface.argtypes = [ctypes.c_void_p]

sdl.SDL_PollEvent.argtypes = [ctypes.c_void_p]
sdl.SDL_PollEvent.restype = ctypes.c_int
sdl.SDL_JoystickUpdate.argtypes = []
sdl.SDL_JoystickUpdate.restype = None

sdl.SDL_NumJoysticks.restype = ctypes.c_int
sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
sdl.SDL_JoystickClose.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickNumButtons.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickNumButtons.restype = ctypes.c_int
sdl.SDL_JoystickNumAxes.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickNumAxes.restype = ctypes.c_int
sdl.SDL_JoystickGetButton.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetButton.restype = ctypes.c_uint8
sdl.SDL_JoystickGetAxis.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetAxis.restype = ctypes.c_int16
sdl.SDL_JoystickGetHat.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetHat.restype = ctypes.c_uint8

ttf.TTF_Init.restype = ctypes.c_int
ttf.TTF_Quit.restype = None
ttf.TTF_OpenFont.argtypes = [ctypes.c_char_p, ctypes.c_int]
ttf.TTF_OpenFont.restype = ctypes.c_void_p
ttf.TTF_CloseFont.argtypes = [ctypes.c_void_p]
ttf.TTF_RenderUTF8_Blended.argtypes = [ctypes.c_void_p, ctypes.c_char_p, SDL_Color]
ttf.TTF_RenderUTF8_Blended.restype = ctypes.c_void_p
ttf.TTF_SizeUTF8.argtypes = [
    ctypes.c_void_p,
    ctypes.c_char_p,
    ctypes.POINTER(ctypes.c_int),
    ctypes.POINTER(ctypes.c_int),
]

# Exact RG35XX H muOS-Keys button indices
BTN_MAP = {
    1: "VOL-",
    2: "VOL+",
    3: "A",
    4: "B",
    5: "Y",
    6: "X",
    7: "L1",
    8: "R1",
    9: "SELECT",
    10: "START",
    11: "F",
    12: "L3",
    13: "L2",
    14: "R2",
    15: "R3",
}


# -----------------------------------------------------------------------------
# Asynchronous Robot Network Client (Auto-Discovery + Non-Blocking HTTP API)
# -----------------------------------------------------------------------------
class RobotClient:
    def __init__(self):
        self.lock = threading.Lock()
        self.robot_ip = self.load_saved_ip()
        self.connected = False
        self.reconnecting = False
        self.status_msg = "Searching for AskalBot..."
        self.rtt_ms = 0
        self.loop_hz = 50
        self.heartbeat_seq = 0
        self.last_heartbeat_ok_time = 0.0
        self.missed_heartbeats = 0

        # Robot State synced with ESP32
        self.mode = "TROT"
        self.init_x = 15.0
        self.init_y = 26.5
        self.init_z = -95.0
        self.servo_speed = 300.0   # Stance / forward-back push speed (deg/s)
        self.swing_speed = 450.0   # Fast foot lift & arch recovery speed (deg/s)
        self.swing_duty = 0.35     # Max trot arch fraction (0.20..0.50; <0.50 = 4-foot overlap)
        self.swing_time_ms = 200.0 # Constant air time (ms) from lift-off to touchdown (ignores throttle)
        self.swing_curve = 1       # 0=Linear, 1=Smoothstep, 2=Sine, 3=Quintic, 4=Cycloid
        self.input_ease = 0.45     # Joystick & tilt ramp smoothing (0.0..1.0)
        self.step_height = 20.0
        self.stride_length = 28.0

        # 4-Bar Linkage Dimensions (mm)
        self.linkage = {
            "coxa": 26.53,
            "femur": 80.0,
            "tibia": 88.0,
            "horn": 26.0,
            "rod": 100.0,
            "cowbell": 45.1,
            "s2x": 20.0,
            "s2y": 20.0,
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

        # Live Control Targets sent at 20Hz
        self.cmd_fwd = 0.0
        self.cmd_turn = 0.0
        self.cmd_strafe = 0.0
        self.cmd_pitch = 0.0
        self.cmd_roll = 0.0
        self.cmd_step = 0

        self._last_sent_ctrl = None
        self._last_ctrl_time = 0.0
        self._last_ping_time = 0.0
        self._pending_pose = None
        self._pending_linkage = None
        self._pending_calib = None
        self._pending_mode = None
        self._running = True

        self.worker_thread = threading.Thread(target=self._network_loop, daemon=True)
        self.worker_thread.start()
        self.trigger_reconnect()

    def load_saved_ip(self):
        try:
            if os.path.exists(CONFIG_CACHE_PATH):
                with open(CONFIG_CACHE_PATH, "r") as f:
                    data = json.load(f)
                    return data.get("ip", "192.168.1.100")
        except Exception:
            pass
        return "192.168.1.100"

    def save_ip(self, ip):
        try:
            with open(CONFIG_CACHE_PATH, "w") as f:
                json.dump({"ip": ip}, f)
        except Exception:
            pass

    def probe_candidate(self, ip, timeout=0.6):
        url = f"http://{ip}/api/config"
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
        threading.Thread(target=self._reconnect_task, daemon=True).start()

    def _reconnect_task(self):
        with self.lock:
            self.status_msg = "Probing saved IP & mDNS..."
            saved_ip = self.robot_ip

        # 1. Try saved IP, mDNS hostnames, and AP IP (192.168.4.1) first
        fast_candidates = []
        if saved_ip:
            fast_candidates.append(saved_ip)
        for c in ["askalbot-rc.local", "askalbot.local", "192.168.4.1"]:
            if c not in fast_candidates:
                fast_candidates.append(c)

        for cand in fast_candidates:
            res = self.probe_candidate(cand, timeout=0.8)
            if res:
                ip, data, rtt = res
                self._apply_config_from_robot(ip, data, rtt)
                self.reconnecting = False
                return

        # 2. Scan active Wi-Fi subnet in parallel for AskalBot /api/config
        with self.lock:
            self.status_msg = "Scanning LAN for AskalBot..."

        subnet_prefix = "192.168.1."
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
            parts = local_ip.split(".")
            if len(parts) == 4:
                subnet_prefix = f"{parts[0]}.{parts[1]}.{parts[2]}."
        except Exception:
            pass

        found = None

        def check_host(host_num):
            ip = f"{subnet_prefix}{host_num}"
            return self.probe_candidate(ip, timeout=0.45)

        with ThreadPoolExecutor(max_workers=32) as ex:
            for r in ex.map(check_host, range(2, 255)):
                if r is not None:
                    found = r
                    break

        if found:
            ip, data, rtt = found
            self._apply_config_from_robot(ip, data, rtt)
        else:
            with self.lock:
                self.connected = False
                self.status_msg = "Robot Offline — Press Reconnect"
        self.reconnecting = False

    def _apply_config_from_robot(self, ip, data, rtt):
        with self.lock:
            self.robot_ip = ip
            self.connected = True
            self.rtt_ms = rtt
            self.missed_heartbeats = 0
            self.heartbeat_seq += 1
            self.last_heartbeat_ok_time = time.time()
            self.status_msg = f"Connected to {ip} (Heartbeat {rtt}ms)"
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
            lnk = data.get("linkage")
            if isinstance(lnk, dict):
                for k in self.linkage:
                    if k in lnk:
                        self.linkage[k] = float(lnk[k])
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
        self.save_ip(ip)

    def _post(self, path, params, timeout=0.45):
        with self.lock:
            ip = self.robot_ip
        query = urllib.parse.urlencode(params)
        url = f"http://{ip}{path}?{query}" if query else f"http://{ip}{path}"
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
                        self.status_msg = f"Active {ip} | Heartbeat OK ({rtt}ms)"
                    return True
        except Exception:
            with self.lock:
                self.missed_heartbeats += 1
                if self.missed_heartbeats >= 2:
                    self.connected = False
                    self.status_msg = f"Connection Lost ({ip}) — Robot Fail-Safe STAND"
        return False

    def _send_heartbeat_ping(self):
        with self.lock:
            ip = self.robot_ip
            was_connected = self.connected
            has_pending_mode = (self._pending_mode is not None)
        url = f"http://{ip}/api/ping"
        t0 = time.time()
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=0.45) as resp:
                if resp.status == 200:
                    rtt = int((time.time() - t0) * 1000)
                    raw = resp.read().decode("utf-8", errors="replace")
                    data = json.loads(raw)
                    with self.lock:
                        self.connected = True
                        self.rtt_ms = rtt
                        self.missed_heartbeats = 0
                        self.heartbeat_seq += 1
                        self.last_heartbeat_ok_time = time.time()
                        if not has_pending_mode and "mode" in data:
                            self.mode = str(data["mode"]).upper()
                        if "hz" in data:
                            self.loop_hz = int(data["hz"])
                        self.status_msg = f"Active {ip} | Heartbeat OK ({rtt}ms)"
                    # If we just auto-reconnected from offline state, refresh full config
                    if not was_connected:
                        res = self.probe_candidate(ip, timeout=0.6)
                        if res:
                            self._apply_config_from_robot(res[0], res[1], res[2])
                    return True
        except urllib.error.HTTPError as he:
            # Backward compatibility if robot hasn't been flashed with /api/ping yet
            if he.code == 404:
                res = self.probe_candidate(ip, timeout=0.5)
                if res:
                    self._apply_config_from_robot(res[0], res[1], res[2])
                    return True
        except Exception:
            pass

        with self.lock:
            self.missed_heartbeats += 1
            if self.missed_heartbeats >= 2:
                self.connected = False
                self.status_msg = f"Offline ({ip}) — Robot Fail-Safe STAND"
        return False

    def set_mode_async(self, mode_str, reset90=False):
        with self.lock:
            self.mode = mode_str
            self._pending_mode = (mode_str, 1 if reset90 else 0)

    def set_control(self, fwd, turn, strafe, pitch, roll, step):
        with self.lock:
            self.cmd_fwd = round(float(fwd), 2)
            self.cmd_turn = round(float(turn), 2)
            self.cmd_strafe = round(float(strafe), 2)
            self.cmd_pitch = round(float(pitch), 2)
            self.cmd_roll = round(float(roll), 2)
            self.cmd_step = 1 if step else 0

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
                "stepH": round(self.step_height, 0),
                "stride": round(self.stride_length, 0),
                "save": 1 if save else 0,
            }

    def queue_linkage_update(self, save=False):
        with self.lock:
            p = dict(self.linkage)
            p["save"] = 1 if save else 0
            self._pending_linkage = p

    def queue_calib_update(self, leg_idx, joint_idx, raw_mode=False):
        with self.lock:
            jd = self.legs[leg_idx][joint_idx]
            self.mode = "CALIB"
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

    def emergency_stop(self):
        with self.lock:
            self.cmd_fwd = 0.0
            self.cmd_turn = 0.0
            self.cmd_strafe = 0.0
            self.cmd_pitch = 0.0
            self.cmd_roll = 0.0
            self.cmd_step = 0
            self.mode = "STAND"
            self._pending_mode = ("STAND", 0)
            self._last_sent_ctrl = None

    def stop_and_close(self):
        self._running = False
        try:
            self._post("/api/disconnect", {}, timeout=0.25)
        except Exception:
            pass
        try:
            self._post(
                "/api/control",
                {"fwd": 0, "turn": 0, "strafe": 0, "pitch": 0, "roll": 0, "step": 0},
                timeout=0.25,
            )
        except Exception:
            pass

    def _network_loop(self):
        while self._running:
            time.sleep(0.04)  # 25Hz network loop
            now = time.time()
            with self.lock:
                is_conn = self.connected
                is_reconn = self.reconnecting
                p_mode = self._pending_mode
                self._pending_mode = None
                p_pose = self._pending_pose
                self._pending_pose = None
                p_linkage = self._pending_linkage
                self._pending_linkage = None
                p_calib = self._pending_calib
                self._pending_calib = None
                ctrl_tuple = (
                    self.cmd_fwd,
                    self.cmd_turn,
                    self.cmd_strafe,
                    self.cmd_pitch,
                    self.cmd_roll,
                    self.cmd_step,
                )

            if not is_conn:
                # Auto-ping saved robot IP every 1.5s while offline to detect reconnection automatically
                if not is_reconn and (now - self._last_ping_time >= 1.50):
                    self._last_ping_time = now
                    self._send_heartbeat_ping()
                continue

            did_io = False

            if p_mode is not None:
                m_str, r90 = p_mode
                params = {"mode": m_str}
                if r90:
                    params["reset90"] = 1
                self._post("/api/mode", params)
                did_io = True

            if p_pose is not None:
                self._post("/api/pose", p_pose)
                did_io = True

            if p_linkage is not None:
                self._post("/api/linkage", p_linkage)
                did_io = True

            if p_calib is not None:
                self._post("/api/calib", p_calib)
                did_io = True

            # Stream joystick control if changed or every 0.35s while non-zero
            any_active = any(abs(v) > 0.01 for v in ctrl_tuple[:5]) or ctrl_tuple[5] != 0
            if ctrl_tuple != self._last_sent_ctrl or (any_active and now - self._last_ctrl_time > 0.35):
                ok = self._post(
                    "/api/control",
                    {
                        "fwd": ctrl_tuple[0],
                        "turn": ctrl_tuple[1],
                        "strafe": ctrl_tuple[2],
                        "pitch": ctrl_tuple[3],
                        "roll": ctrl_tuple[4],
                        "step": ctrl_tuple[5],
                    },
                )
                did_io = True
                if ok:
                    self._last_sent_ctrl = ctrl_tuple
                    self._last_ctrl_time = now

            if did_io:
                self._last_ping_time = now
            elif (now - self._last_ping_time) >= 0.60:
                # Continuous 600ms Heartbeat Ping so firmware Dead-Man's Switch knows controller is alive
                self._last_ping_time = now
                self._send_heartbeat_ping()


# -----------------------------------------------------------------------------
# Main SDL2 4-Page Controller Application
# -----------------------------------------------------------------------------
class AskalBotControllerApp:
    PAGE_MAIN = 0
    PAGE_POSE = 1
    PAGE_SPEED = 2
    PAGE_EASE = 3
    PAGE_CALIB = 4
    PAGE_LINKAGE = 5

    PAGE_NAMES = [
        "1. MAIN",
        "2. POSE",
        "3. SPEED",
        "4. EASE",
        "5. CALIB",
        "6. 4-BAR",
    ]

    CURVE_NAMES = [
        "0: LINEAR (Off)",
        "1: SMOOTHSTEP",
        "2: SINE IN-OUT",
        "3: QUINTIC (Snap)",
        "4: CYCLOID (Spot)",
    ]

    def __init__(self):
        sdl.SDL_Init(0x00000220)  # VIDEO | JOYSTICK
        ttf.TTF_Init()

        self.win = sdl.SDL_CreateWindow(b"AskalBot Controller", 0, 0, SCREEN_W, SCREEN_H, 0)
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002)
        if not self.rend:
            self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000001)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 1)

        # Load Fonts
        cand_sans = [
            "/mnt/mmc/MUOS/application/WiFi Manager/fonts/DejaVuSans.ttf",
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        cand_mono = [
            "/mnt/mmc/MUOS/application/WiFi Manager/fonts/DejaVuSansMono.ttf",
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
        font_sans = b"/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf"
        for p in cand_sans:
            if os.path.exists(p):
                font_sans = p.encode("utf-8")
                break
        font_mono = b"/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSansMono.ttf"
        for p in cand_mono:
            if os.path.exists(p):
                font_mono = p.encode("utf-8")
                break

        self.font_title = ttf.TTF_OpenFont(font_sans, 15)
        self.font_btn = ttf.TTF_OpenFont(font_sans, 13)
        self.font_label = ttf.TTF_OpenFont(font_sans, 12)
        self.font_small = ttf.TTF_OpenFont(font_sans, 11)
        self.font_mono = ttf.TTF_OpenFont(font_mono, 12)

        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.robot = RobotClient()

        self.running = True
        self.current_page = self.PAGE_MAIN

        # Raw Controller States
        self.buttons = {k: False for k in BTN_MAP.values()}
        self.buttons.update({"UP": False, "DOWN": False, "LEFT": False, "RIGHT": False})
        self.prev_buttons = dict(self.buttons)
        self.lx = 0.0
        self.ly = 0.0
        self.rx = 0.0
        self.ry = 0.0

        # Page 1 (Main HUD) States
        self.left_x_mode = "TURN"  # "TURN" (Car Ackermann radius) or "STRAFE" (Crab walk)
        self.march_in_place = False
        self.main_focus_idx = 0  # 0: Stick Mode toggle, 1: March in Place toggle, 2: Reconnect
        self.estop_flash_until = 0.0
        self.toast_msg = ""
        self.toast_until = 0.0

        # Pages 2, 3, 4 Virtual Mouse & UI Focus State
        self.mouse_x = 320.0
        self.mouse_y = 240.0
        self.mouse_down = False
        self.mouse_just_pressed = False
        self.ui_hotspots = []  # List of dicts: {"rect": (x,y,w,h), "type": "button"|"slider", "action": fn, "drag": fn}

        # D-Pad focus indices on settings pages
        self.pose_focus_idx = 0     # 0..4 sliders, 5=Reset, 6=Save
        self.speed_focus_idx = 0    # 0=Stance, 1=Swing, 2=AirTime, 3=MaxDuty
        self.ease_focus_idx = 0     # 0..4 curves, 5=InputEase, 6=AirTime
        self.calib_leg_idx = 0      # 0=FL, 1=FR, 2=RL, 3=RR
        self.calib_focus_idx = 0    # 0..5 across the 3 joints
        self.linkage_focus_idx = 0  # 0..7 sliders, 8=Reset, 9=Save

        self.last_dpad_time = 0.0

    def show_toast(self, msg, duration=1.8):
        self.toast_msg = msg
        self.toast_until = time.time() + duration

    # -------------------------------------------------------------------------
    # Low-Level Drawing Helpers
    # -------------------------------------------------------------------------
    def set_color(self, r, g, b, a=255):
        sdl.SDL_SetRenderDrawColor(self.rend, int(r), int(g), int(b), int(a))

    def fill_rect(self, x, y, w, h, r, g, b, a=255):
        rect = SDL_Rect(int(x), int(y), int(w), int(h))
        self.set_color(r, g, b, a)
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(rect))

    def draw_rect(self, x, y, w, h, r, g, b, a=255, thickness=1):
        self.set_color(r, g, b, a)
        for i in range(thickness):
            rect = SDL_Rect(int(x + i), int(y + i), int(w - i * 2), int(h - i * 2))
            sdl.SDL_RenderDrawRect(self.rend, ctypes.byref(rect))

    def draw_line(self, x1, y1, x2, y2, r, g, b, a=255):
        self.set_color(r, g, b, a)
        sdl.SDL_RenderDrawLine(self.rend, int(x1), int(y1), int(x2), int(y2))

    def draw_thick_line(self, x1, y1, x2, y2, thickness, r, g, b, a=255):
        self.set_color(r, g, b, a)
        dx = x2 - x1
        dy = y2 - y1
        length = math.hypot(dx, dy)
        if length < 0.5:
            return
        nx = -dy / length
        ny = dx / length
        half = thickness / 2.0
        steps = max(1, int(round(thickness)))
        for i in range(steps + 1):
            off = -half + (i / float(steps)) * thickness
            ox = nx * off
            oy = ny * off
            sdl.SDL_RenderDrawLine(self.rend, int(round(x1 + ox)), int(round(y1 + oy)), int(round(x2 + ox)), int(round(y2 + oy)))

    def fill_circle(self, cx, cy, radius, r, g, b, a=255):
        self.set_color(r, g, b, a)
        rad = int(radius)
        r2 = rad * rad
        for dy in range(-rad, rad + 1):
            dx = int(math.isqrt(max(0, r2 - dy * dy)))
            rect = SDL_Rect(int(cx - dx), int(cy + dy), int(dx * 2 + 1), 1)
            sdl.SDL_RenderFillRect(self.rend, ctypes.byref(rect))

    def draw_heart(self, cx, cy, size, r, g, b, a=255):
        """Renders a smooth filled heart icon centered at (cx, cy) with half-width `size`."""
        s = max(3.0, float(size))
        lobe_r = s * 0.54
        lobe_offset_x = s * 0.46
        lobe_cy = cy - s * 0.25

        # Top-left and top-right rounded lobes
        self.fill_circle(cx - lobe_offset_x, lobe_cy, lobe_r, r, g, b, a)
        self.fill_circle(cx + lobe_offset_x, lobe_cy, lobe_r, r, g, b, a)

        # Lower tapering V-body from lobe equator down to the bottom tip
        self.set_color(r, g, b, a)
        top_y = int(lobe_cy)
        bot_y = int(cy + s * 0.95)
        span_y = max(1, bot_y - top_y)
        for y in range(top_y, bot_y + 1):
            t = (y - top_y) / float(span_y)
            # Slightly curved taper for a classic full heart silhouette
            half_w = int(round(s * ((1.0 - t) ** 0.82)))
            if half_w >= 0:
                rect = SDL_Rect(int(cx - half_w), int(y), int(half_w * 2 + 1), 1)
                sdl.SDL_RenderFillRect(self.rend, ctypes.byref(rect))

        # Specular shine dot on upper-left lobe when opaque
        if a >= 200 and s >= 5.5:
            shine_r = max(1, int(s * 0.16))
            self.fill_circle(
                int(cx - lobe_offset_x - lobe_r * 0.25),
                int(lobe_cy - lobe_r * 0.25),
                shine_r,
                255,
                205,
                220,
                220,
            )

    def draw_circle(self, cx, cy, radius, r, g, b, a=255, thickness=2):
        self.set_color(r, g, b, a)
        r_out = int(radius)
        r_in = max(0, r_out - thickness)
        ro2 = r_out * r_out
        ri2 = r_in * r_in
        for dy in range(-r_out, r_out + 1):
            dx_out = int(math.isqrt(max(0, ro2 - dy * dy)))
            if abs(dy) <= r_in:
                dx_in = int(math.isqrt(max(0, ri2 - dy * dy)))
                r_left = SDL_Rect(int(cx - dx_out), int(cy + dy), int(dx_out - dx_in + 1), 1)
                r_right = SDL_Rect(int(cx + dx_in), int(cy + dy), int(dx_out - dx_in + 1), 1)
                sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r_left))
                sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r_right))
            else:
                r_full = SDL_Rect(int(cx - dx_out), int(cy + dy), int(dx_out * 2 + 1), 1)
                sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r_full))

    def render_text(self, text, x, y, font, r=255, g=255, b=255, align="left"):
        if not text or not font:
            return 0, 0
        w, h = ctypes.c_int(), ctypes.c_int()
        c_text = str(text).encode("utf-8")
        ttf.TTF_SizeUTF8(font, c_text, ctypes.byref(w), ctypes.byref(h))
        pos_x, pos_y = int(x), int(y)
        if align == "center":
            pos_x = int(x - w.value // 2)
        elif align == "right":
            pos_x = int(x - w.value)
        elif align == "center_both":
            pos_x = int(x - w.value // 2)
            pos_y = int(y - h.value // 2)

        col = SDL_Color(int(r), int(g), int(b), 255)
        surf = ttf.TTF_RenderUTF8_Blended(font, c_text, col)
        if surf:
            tex = sdl.SDL_CreateTextureFromSurface(self.rend, surf)
            sdl.SDL_FreeSurface(surf)
            if tex:
                dst = SDL_Rect(pos_x, pos_y, w.value, h.value)
                sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
                sdl.SDL_DestroyTexture(tex)
        return w.value, h.value

    def point_in_rect(self, px, py, rect):
        rx, ry, rw, rh = rect
        return (rx <= px <= rx + rw) and (ry <= py <= ry + rh)

    def register_hotspot(self, x, y, w, h, on_click=None, on_drag=None):
        self.ui_hotspots.append({
            "rect": (x, y, w, h),
            "on_click": on_click,
            "on_drag": on_drag,
        })

    def draw_interactive_button(
        self,
        x,
        y,
        w,
        h,
        label,
        active=False,
        focused=False,
        active_bg=(0, 229, 255),
        active_fg=(10, 14, 22),
        idle_bg=(28, 35, 54),
        font=None,
        on_click=None,
    ):
        use_font = font or self.font_btn
        hovered = (self.current_page != self.PAGE_MAIN) and self.point_in_rect(self.mouse_x, self.mouse_y, (x, y, w, h))

        if active:
            self.fill_rect(x, y, w, h, active_bg[0], active_bg[1], active_bg[2], 255)
            fg = active_fg
        elif hovered:
            self.fill_rect(x, y, w, h, min(255, idle_bg[0] + 22), min(255, idle_bg[1] + 28), min(255, idle_bg[2] + 38), 255)
            fg = (255, 255, 255)
        else:
            self.fill_rect(x, y, w, h, idle_bg[0], idle_bg[1], idle_bg[2], 255)
            fg = (210, 222, 240)

        if focused or hovered:
            self.draw_rect(x - 1, y - 1, w + 2, h + 2, 255, 214, 0, 255, thickness=2)
        else:
            border_col = (255, 255, 255) if active else (58, 72, 106)
            self.draw_rect(x, y, w, h, border_col[0], border_col[1], border_col[2], 255, thickness=1)

        self.render_text(label, x + w // 2, y + h // 2, use_font, fg[0], fg[1], fg[2], align="center_both")
        if on_click is not None:
            self.register_hotspot(x, y, w, h, on_click=on_click)

    def draw_slider_row(
        self,
        x,
        y,
        w,
        h,
        title,
        val,
        min_v,
        max_v,
        unit,
        fmt="{:.1f}",
        focused=False,
        accent=(0, 229, 255),
        on_change=None,
    ):
        # Row Card Background
        hovered = self.point_in_rect(self.mouse_x, self.mouse_y, (x, y, w, h))
        bg = (24, 30, 46) if not (focused or hovered) else (30, 38, 58)
        self.fill_rect(x, y, w, h, bg[0], bg[1], bg[2])
        if focused:
            self.draw_rect(x, y, w, h, 255, 214, 0, 255, thickness=2)
        else:
            self.draw_rect(x, y, w, h, 48, 60, 90, 255, thickness=1)

        # Label on Left
        self.render_text(title, x + 12, y + h // 2, self.font_label, 220, 230, 245, align="left")
        # Value on Right
        val_str = f"{fmt.format(val)} {unit}".strip()
        self.render_text(val_str, x + w - 12, y + h // 2, self.font_mono, accent[0], accent[1], accent[2], align="right")

        # Track Bar in Middle
        tx = x + 210
        tw = w - 325
        ty = y + h // 2 - 5
        th = 10

        self.fill_rect(tx, ty, tw, th, 12, 15, 24)
        self.draw_rect(tx, ty, tw, th, 60, 74, 108)

        ratio = max(0.0, min(1.0, (val - min_v) / max(1e-6, (max_v - min_v))))
        fill_w = int(tw * ratio)
        if fill_w > 0:
            self.fill_rect(tx, ty, fill_w, th, accent[0], accent[1], accent[2])

        # Thumb Knob
        kx = int(tx + fill_w)
        ky = y + h // 2
        self.fill_circle(kx, ky, 8, 255, 255, 255)
        self.draw_circle(kx, ky, 8, accent[0], accent[1], accent[2], thickness=2)

        if on_change is not None:
            def handle_drag(mx, my):
                r = max(0.0, min(1.0, (mx - tx) / float(max(1, tw))))
                new_v = min_v + r * (max_v - min_v)
                on_change(new_v)

            self.register_hotspot(tx - 10, y + 2, tw + 20, h - 4, on_click=lambda: handle_drag(self.mouse_x, self.mouse_y), on_drag=handle_drag)

    # -------------------------------------------------------------------------
    # Input Processing
    # -------------------------------------------------------------------------
    def poll_inputs(self, dt):
        self.prev_buttons = dict(self.buttons)
        self.mouse_just_pressed = False

        ev = ctypes.create_string_buffer(64)
        while sdl.SDL_PollEvent(ev):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:  # SDL_QUIT
                self.running = False

        sdl.SDL_JoystickUpdate()
        if not self.joy and sdl.SDL_NumJoysticks() > 0:
            self.joy = sdl.SDL_JoystickOpen(0)

        if self.joy:
            for btn_id, name in BTN_MAP.items():
                self.buttons[name] = bool(sdl.SDL_JoystickGetButton(self.joy, btn_id))

            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            self.buttons["UP"] = bool(hat & 0x01)
            self.buttons["RIGHT"] = bool(hat & 0x02)
            self.buttons["DOWN"] = bool(hat & 0x04)
            self.buttons["LEFT"] = bool(hat & 0x08)

            num_axes = sdl.SDL_JoystickNumAxes(self.joy)
            if num_axes >= 2:
                raw_lx = sdl.SDL_JoystickGetAxis(self.joy, 0) / 32767.0
                raw_ly = sdl.SDL_JoystickGetAxis(self.joy, 1) / 32767.0
                self.lx = 0.0 if abs(raw_lx) < 0.09 else max(-1.0, min(1.0, raw_lx))
                self.ly = 0.0 if abs(raw_ly) < 0.09 else max(-1.0, min(1.0, raw_ly))
            if num_axes >= 4:
                raw_rx = sdl.SDL_JoystickGetAxis(self.joy, 2) / 32767.0
                raw_ry = sdl.SDL_JoystickGetAxis(self.joy, 3) / 32767.0
                self.rx = 0.0 if abs(raw_rx) < 0.09 else max(-1.0, min(1.0, raw_rx))
                self.ry = 0.0 if abs(raw_ry) < 0.09 else max(-1.0, min(1.0, raw_ry))

        # 1. Immediate Exit Combo: F + START
        if self.buttons["F"] and self.buttons["START"]:
            self.robot.stop_and_close()
            self.running = False
            return

        # 2. Global Emergency Stop: X Button
        if self.just_pressed("X"):
            self.march_in_place = False
            self.robot.emergency_stop()
            self.estop_flash_until = time.time() + 1.8
            self.show_toast("EMERGENCY STOP ACTIVATED — Robot set to STAND")

        # 3. Page Switch: SELECT Button
        if self.just_pressed("SELECT"):
            self.switch_page((self.current_page + 1) % len(self.PAGE_NAMES))
            return

        # 4. Page-Specific Input Handling
        if self.current_page == self.PAGE_MAIN:
            self.handle_main_page_inputs()
        else:
            self.handle_settings_page_inputs(dt)

    def just_pressed(self, name):
        return self.buttons.get(name, False) and not self.prev_buttons.get(name, False)

    def switch_page(self, new_page):
        self.current_page = new_page
        # Whenever leaving Main Page, immediately stop robot movement!
        if self.current_page != self.PAGE_MAIN:
            self.march_in_place = False
            self.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)

    def activate_main_toolbar_item(self, idx):
        if idx == 0:
            self.left_x_mode = "STRAFE" if self.left_x_mode == "TURN" else "TURN"
            self.show_toast(f"Left Joystick X-Axis: {self.left_x_mode} Mode")
        elif idx == 1:
            self.march_in_place = not self.march_in_place
            state = "ENABLED" if self.march_in_place else "DISABLED"
            self.show_toast(f"March in Place: {state}")
        elif idx == 2:
            self.robot.trigger_reconnect()
            self.show_toast("Reconnecting to AskalBot...")

    def handle_main_page_inputs(self):
        # Shoulder Mode Buttons: L1=TROT, L2=WALK, R2=STAND, R1=SLEEP
        if self.just_pressed("L1"):
            self.robot.set_mode_async("TROT")
            self.show_toast("Mode: TROT (2-Beat Diagonal Gait)")
        elif self.just_pressed("L2"):
            self.robot.set_mode_async("WALK")
            self.show_toast("Mode: WALK (4-Beat Crawl Gait)")
        elif self.just_pressed("R2"):
            self.robot.set_mode_async("STAND")
            self.show_toast("Mode: STAND Pose")
        elif self.just_pressed("R1"):
            self.march_in_place = False
            self.robot.set_mode_async("SLEEP")
            self.show_toast("Mode: SLEEP Pose")

        # D-Pad Navigation on Main Page Toolbar (3 buttons: 0=Turn/Strafe, 1=March, 2=Reconnect)
        if self.just_pressed("LEFT") or self.just_pressed("UP"):
            self.main_focus_idx = (self.main_focus_idx - 1) % 3
        elif self.just_pressed("RIGHT") or self.just_pressed("DOWN"):
            self.main_focus_idx = (self.main_focus_idx + 1) % 3

        # Press START or L3 (Left Stick Click) to toggle the highlighted Main Page toolbar button
        # (keeping A, B, Y 100% reserved on the Main Page!)
        if (self.just_pressed("START") and not self.buttons["F"]) or self.just_pressed("L3"):
            self.activate_main_toolbar_item(self.main_focus_idx)

        # Reserved Buttons A, B, Y Notification
        for r_btn in ("A", "B", "Y"):
            if self.just_pressed(r_btn):
                self.show_toast(f"Button ({r_btn}) is reserved for custom features")

        # Compute Robot Locomotion & Attitude from Left & Right Joysticks
        # Note: SDL Joystick Y-axis is negative when pushed UP (Forward / Pitch Up)
        fwd = -self.ly
        if self.left_x_mode == "TURN":
            turn = self.lx
            strafe = 0.0
        else:
            turn = 0.0
            strafe = self.lx

        pitch = -self.ry
        roll = self.rx

        self.robot.set_control(fwd, turn, strafe, pitch, roll, self.march_in_place)

    def handle_settings_page_inputs(self, dt):
        # Safety lock: ensure robot locomotion is zeroed while on settings pages
        self.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)

        # 1. Move Virtual Mouse Cursor with Left Joystick
        mouse_speed = 380.0
        self.mouse_x = max(6.0, min(SCREEN_W - 6.0, self.mouse_x + self.lx * mouse_speed * dt))
        self.mouse_y = max(6.0, min(SCREEN_H - 6.0, self.mouse_y + self.ly * mouse_speed * dt))

        self.mouse_just_pressed = self.just_pressed("A") or self.just_pressed("L3")
        self.mouse_down = self.buttons["A"] or self.buttons["L3"]

        # Check Virtual Mouse Clicks & Drags against registered UI hotspots
        if self.mouse_just_pressed:
            for hs in reversed(self.ui_hotspots):
                if self.point_in_rect(self.mouse_x, self.mouse_y, hs["rect"]):
                    if hs["on_click"]:
                        hs["on_click"]()
                    break
        elif self.mouse_down:
            for hs in reversed(self.ui_hotspots):
                if hs["on_drag"] and self.point_in_rect(self.mouse_x, self.mouse_y, hs["rect"]):
                    hs["on_drag"](self.mouse_x, self.mouse_y)
                    break

        # 2. D-Pad & Right-Stick Navigation on Settings Pages
        now = time.time()
        dpad_ready = (now - self.last_dpad_time) >= 0.14
        dx = (-1 if self.buttons["LEFT"] else (1 if self.buttons["RIGHT"] else 0))
        dy = (-1 if self.buttons["UP"] else (1 if self.buttons["DOWN"] else 0))
        if abs(self.rx) > 0.35 and dx == 0:
            dx = 1 if self.rx > 0 else -1

        if self.current_page == self.PAGE_POSE:
            if dpad_ready and dy != 0:
                self.pose_focus_idx = (self.pose_focus_idx + dy) % 7
                self.last_dpad_time = now
            elif dpad_ready and dx != 0:
                self.nudge_pose_control(self.pose_focus_idx, dx)
                self.last_dpad_time = now

        elif self.current_page == self.PAGE_SPEED:
            if dpad_ready and dy != 0:
                self.speed_focus_idx = (self.speed_focus_idx + dy) % 4
                self.last_dpad_time = now
            elif dpad_ready and dx != 0:
                if self.speed_focus_idx == 0:
                    self.set_servo_speed(self.robot.servo_speed + dx * 15.0)
                elif self.speed_focus_idx == 1:
                    self.set_swing_speed(self.robot.swing_speed + dx * 15.0)
                elif self.speed_focus_idx == 2:
                    self.set_swing_time_ms(self.robot.swing_time_ms + dx * 10.0)
                elif self.speed_focus_idx == 3:
                    self.set_swing_duty(self.robot.swing_duty + dx * 0.02)
                self.last_dpad_time = now

        elif self.current_page == self.PAGE_EASE:
            if dpad_ready and dy != 0:
                self.ease_focus_idx = (self.ease_focus_idx + dy) % 7
                self.last_dpad_time = now
            elif dpad_ready and dx != 0:
                if self.ease_focus_idx < 5:
                    self.set_swing_curve((self.robot.swing_curve + dx) % 5)
                elif self.ease_focus_idx == 5:
                    self.set_input_ease(self.robot.input_ease + dx * 0.05)
                elif self.ease_focus_idx == 6:
                    self.set_swing_time_ms(self.robot.swing_time_ms + dx * 10.0)
                self.last_dpad_time = now

        elif self.current_page == self.PAGE_CALIB:
            if self.just_pressed("L1"):
                self.calib_leg_idx = (self.calib_leg_idx - 1) % 4
            elif self.just_pressed("R1"):
                self.calib_leg_idx = (self.calib_leg_idx + 1) % 4

            if dpad_ready and dy != 0:
                self.calib_focus_idx = (self.calib_focus_idx + dy) % 6
                self.last_dpad_time = now
            elif dpad_ready and dx != 0:
                self.nudge_calib_control(self.calib_focus_idx, dx)
                self.last_dpad_time = now

        elif self.current_page == self.PAGE_LINKAGE:
            if dpad_ready and dy != 0:
                self.linkage_focus_idx = (self.linkage_focus_idx + dy) % 10
                self.last_dpad_time = now
            elif dpad_ready and dx != 0:
                self.nudge_linkage_control(self.linkage_focus_idx, dx)
                self.last_dpad_time = now

    def nudge_pose_control(self, idx, direction):
        with self.robot.lock:
            if idx == 0:
                self.robot.init_x = max(-50.0, min(50.0, self.robot.init_x + direction * 1.0))
            elif idx == 1:
                self.robot.init_y = max(5.0, min(55.0, self.robot.init_y + direction * 0.5))
            elif idx == 2:
                self.robot.init_z = max(-135.0, min(-45.0, self.robot.init_z + direction * 1.0))
            elif idx == 3:
                self.robot.step_height = max(5.0, min(35.0, self.robot.step_height + direction * 1.0))
            elif idx == 4:
                self.robot.stride_length = max(5.0, min(50.0, self.robot.stride_length + direction * 1.0))
        if idx <= 4:
            self.robot.queue_pose_update(save=False)

    def set_servo_speed(self, new_spd):
        with self.robot.lock:
            self.robot.servo_speed = max(60.0, min(800.0, round(new_spd / 5.0) * 5.0))
        self.robot.queue_pose_update(save=False)

    def set_swing_speed(self, new_spd):
        with self.robot.lock:
            self.robot.swing_speed = max(60.0, min(800.0, round(new_spd / 5.0) * 5.0))
        self.robot.queue_pose_update(save=False)

    def set_swing_duty(self, new_duty):
        with self.robot.lock:
            self.robot.swing_duty = round(max(0.20, min(0.50, new_duty)), 2)
        self.robot.queue_pose_update(save=False)

    def set_swing_time_ms(self, new_ms):
        with self.robot.lock:
            self.robot.swing_time_ms = round(max(80.0, min(450.0, round(new_ms / 5.0) * 5.0)), 0)
        self.robot.queue_pose_update(save=False)

    def set_input_ease(self, new_ease):
        with self.robot.lock:
            self.robot.input_ease = round(max(0.0, min(1.0, new_ease)), 2)
        self.robot.queue_pose_update(save=False)

    def set_swing_curve(self, curve_idx):
        idx = max(0, min(4, int(curve_idx)))
        with self.robot.lock:
            self.robot.swing_curve = idx
        self.robot.queue_pose_update(save=False)
        self.show_toast(f"Swing Curve: {self.CURVE_NAMES[idx]}")

    def eval_swing_curve(self, curve, s):
        sx = s
        sz = math.sin(s * math.pi)
        if curve == 1:
            sx = s * s * (3.0 - 2.0 * s)
            sz = sz * sz
        elif curve == 2:
            sx = 0.5 - 0.5 * math.cos(s * math.pi)
            sz = max(0.0, sz) ** 1.5
        elif curve == 3:
            sx = s * s * s * (s * (s * 6.0 - 15.0) + 10.0)
            sz = sz * sz * sz
        elif curve == 4:
            t = 2.0 * math.pi * s
            sx = s - math.sin(t) / (2.0 * math.pi)
            sz = 0.5 * (1.0 - math.cos(t))
        return sx, sz

    def set_linkage_param(self, key, val, min_v, max_v, decimals=1):
        with self.robot.lock:
            self.robot.linkage[key] = round(max(min_v, min(max_v, val)), decimals)
        self.robot.queue_linkage_update(save=False)

    def nudge_linkage_control(self, idx, direction):
        specs = [
            ("femur", 40.0, 140.0, 0.1, 1),
            ("tibia", 40.0, 150.0, 0.1, 1),
            ("horn", 10.0, 50.0, 0.1, 1),
            ("rod", 40.0, 160.0, 0.1, 1),
            ("cowbell", 15.0, 80.0, 0.1, 1),
            ("coxa", 10.0, 50.0, 0.1, 2),
            ("s2x", -50.0, 50.0, 0.1, 1),
            ("s2y", -50.0, 50.0, 0.1, 1),
        ]
        if 0 <= idx < len(specs):
            k, mn, mx, step, dec = specs[idx]
            with self.robot.lock:
                cur = self.robot.linkage[k]
            self.set_linkage_param(k, cur + direction * step, mn, mx, dec)

    def nudge_calib_control(self, idx, direction):
        j_idx = idx // 2
        is_offset = (idx % 2) == 1
        with self.robot.lock:
            jd = self.robot.legs[self.calib_leg_idx][j_idx]
            if not is_offset:
                jd["angle"] = max(0.0, min(180.0, jd["angle"] + direction * 2.0))
            else:
                jd["offset"] = max(-90.0, min(90.0, jd["offset"] + direction * 0.5))
        self.robot.queue_calib_update(self.calib_leg_idx, j_idx, raw_mode=(not is_offset))

    # -------------------------------------------------------------------------
    # Rendering Pipeline
    # -------------------------------------------------------------------------
    def draw_header_and_tabs(self):
        # Top Header Bar (y=0..30)
        self.fill_rect(0, 0, SCREEN_W, 30, 18, 22, 34)
        self.render_text("ASKALBOT 3DOF CONTROLLER", 12, 7, self.font_title, 0, 229, 255)

        # Connection & Live Heartbeat Pulse Badge
        with self.robot.lock:
            conn = self.robot.connected
            reconn = self.robot.reconnecting
            ip = self.robot.robot_ip
            rtt = self.robot.rtt_ms
            hb_age = time.time() - self.robot.last_heartbeat_ok_time

        if reconn:
            badge_col = (255, 171, 0)
            heart_col = (255, 171, 0)
            badge_txt = "SCANNING LAN..."
            scale = 1.0 + 0.15 * abs(math.sin(time.time() * 5.0))
        elif conn:
            badge_col = (0, 230, 118)
            heart_col = (255, 46, 99)  # Vibrant ruby-crimson beating heart
            badge_txt = f"ONLINE {ip} | {rtt}ms"
            # Realistic "Lub-Dub" double-beat cardiac cycle
            phase = (time.time() * 1.35) % 1.0
            if phase < 0.13:
                scale = 1.0 + 0.36 * math.sin((phase / 0.13) * math.pi)
            elif 0.17 <= phase < 0.30:
                scale = 1.0 + 0.22 * math.sin(((phase - 0.17) / 0.13) * math.pi)
            else:
                scale = 1.0
        else:
            badge_col = (255, 82, 82)
            heart_col = (85, 95, 118)  # Cold static grey heart when disconnected
            badge_txt = f"OFFLINE ({ip}) [FAIL-SAFE]"
            scale = 0.92

        h_cx, h_cy = 252, 15
        base_size = 7.0 * scale
        if conn and scale > 1.06:
            # Outer pulse glow halo during beat
            self.draw_heart(h_cx, h_cy, base_size + 2.5, 255, 80, 130, 90)
        self.draw_heart(h_cx, h_cy, base_size, heart_col[0], heart_col[1], heart_col[2], 255)
        if not conn and not reconn:
            # Diagonal flatline slash across offline heart
            self.draw_line(h_cx - 7, h_cy - 6, h_cx + 7, h_cy + 6, 255, 82, 82)

        self.render_text(badge_txt, 267, 8, self.font_small, badge_col[0], badge_col[1], badge_col[2])
        self.render_text("[F+START] Quit", SCREEN_W - 10, 8, self.font_small, 150, 165, 190, align="right")

        # 5 Page Navigation Tabs (y=32..62)
        self.fill_rect(0, 31, SCREEN_W, 33, 14, 18, 28)
        num_tabs = len(self.PAGE_NAMES)
        tab_w = (SCREEN_W - 16 - (num_tabs - 1) * 2) // num_tabs
        for idx, pname in enumerate(self.PAGE_NAMES):
            tx = 8 + idx * (tab_w + 2)
            ty = 34
            is_cur = (self.current_page == idx)
            self.draw_interactive_button(
                tx,
                ty,
                tab_w,
                26,
                pname,
                active=is_cur,
                active_bg=(0, 229, 255),
                active_fg=(10, 14, 22),
                idle_bg=(24, 30, 46),
                font=self.font_small,
                on_click=lambda p=idx: self.switch_page(p),
            )
        self.draw_line(0, 64, SCREEN_W, 64, 45, 58, 88)

    def draw_main_page(self):
        with self.robot.lock:
            cur_mode = self.robot.mode
            ix, iy, iz = self.robot.init_x, self.robot.init_y, self.robot.init_z
            spd = self.robot.servo_speed

        # 1. Shoulder Mode Row: L1=TROT, L2=WALK | R2=STAND, R1=SLEEP (Exact L1 L2 - R2 R1 order!)
        sy = 70
        self.draw_interactive_button(
            14, sy, 136, 32, "L1: TROT", active=(cur_mode == "TROT"), active_bg=(0, 229, 255)
        )
        self.draw_interactive_button(
            158, sy, 136, 32, "L2: WALK", active=(cur_mode == "WALK"), active_bg=(41, 182, 246)
        )
        self.draw_interactive_button(
            346, sy, 136, 32, "R2: STAND", active=(cur_mode == "STAND"), active_bg=(0, 230, 118)
        )
        self.draw_interactive_button(
            490, sy, 136, 32, "R1: SLEEP", active=(cur_mode == "SLEEP"), active_bg=(171, 71, 188), active_fg=(255, 255, 255)
        )

        # 2. D-Pad Navigable Toolbar Row (y=110..146)
        ty = 110
        # Button 0: Left Joystick X-Axis Mode (TURN vs STRAFE)
        mode_label = f"L-STICK X: {self.left_x_mode}"
        mode_col = (0, 229, 255) if self.left_x_mode == "TURN" else (255, 171, 0)
        self.draw_interactive_button(
            14,
            ty,
            210,
            34,
            mode_label,
            active=True,
            focused=(self.main_focus_idx == 0),
            active_bg=mode_col,
            font=self.font_label,
        )

        # Button 1: March in Place Toggle
        march_label = f"MARCH IN PLACE: {'ON' if self.march_in_place else 'OFF'}"
        self.draw_interactive_button(
            234,
            ty,
            210,
            34,
            march_label,
            active=self.march_in_place,
            focused=(self.main_focus_idx == 1),
            active_bg=(0, 230, 118),
            font=self.font_label,
        )

        # Button 2: Reconnect Button
        self.draw_interactive_button(
            454,
            ty,
            172,
            34,
            "RECONNECT WIFI",
            active=self.robot.reconnecting,
            focused=(self.main_focus_idx == 2),
            active_bg=(255, 171, 0),
            font=self.font_label,
        )

        # 3. Main Telemetry & Dual Joystick Radar Area (y=154..404)
        # Left Stick Panel (x=14..214)
        self.fill_rect(14, 154, 200, 248, 18, 22, 34)
        self.draw_rect(14, 154, 200, 248, 42, 54, 82)
        l_title = "LEFT STICK (FWD + TURN)" if self.left_x_mode == "TURN" else "LEFT STICK (FWD + STRAFE)"
        self.render_text(l_title, 114, 164, self.font_small, 0, 229, 255, align="center")

        self.draw_radar_gauge(114, 246, 56, self.lx, self.ly, (0, 229, 255) if self.left_x_mode == "TURN" else (255, 171, 0))

        fwd_val = -self.ly
        x_val = self.lx
        if self.left_x_mode == "TURN":
            self.render_text(f"FWD : {fwd_val:+.2f}   TURN: {x_val:+.2f}", 114, 316, self.font_mono, 210, 225, 245, align="center")
            # Calculate & Display Car-Like Turning Radius R and Inner/Outer Stride %
            abs_u = abs(x_val)
            if abs(fwd_val) <= 0.12 and abs_u > 0.08:
                r_text = "Radius R: 0 mm (In-Place Pivot)"
                s_l = x_val * 75.0
                s_r = -x_val * 75.0
            elif abs_u < 0.05:
                r_text = "Radius R: INF (Straight)"
                s_l = fwd_val * 100.0
                s_r = fwd_val * 100.0
            else:
                r_mm = (BODY_WIDTH * 0.5) * ((2.0 - abs_u) / abs_u)
                dir_str = "R" if x_val > 0 else "L"
                r_text = f"Turn Radius R: {r_mm:.0f} mm ({dir_str})"
                if x_val > 0:
                    s_l = fwd_val * 100.0
                    s_r = fwd_val * (1.0 - abs_u) * 100.0
                else:
                    s_l = fwd_val * (1.0 - abs_u) * 100.0
                    s_r = fwd_val * 100.0
            self.render_text(r_text, 114, 340, self.font_small, 0, 229, 255, align="center")
            self.render_text(f"Stride L:{s_l:+4.0f}%  R:{s_r:+4.0f}%", 114, 360, self.font_mono, 150, 175, 205, align="center")
        else:
            self.render_text(f"FWD : {fwd_val:+.2f}   STRF: {x_val:+.2f}", 114, 316, self.font_mono, 210, 225, 245, align="center")
            self.render_text("Mode: Lateral Crab Strafe", 114, 340, self.font_small, 255, 171, 0, align="center")
            self.render_text(f"Coxa Lat: {x_val * 100.0:+4.0f}%", 114, 360, self.font_mono, 150, 175, 205, align="center")

        # Center Robot Status & E-Stop Panel (x=222..418)
        self.fill_rect(222, 154, 196, 248, 18, 22, 34)
        self.draw_rect(222, 154, 196, 248, 42, 54, 82)
        self.render_text("CHASSIS & SHORTCUTS", 320, 164, self.font_small, 0, 230, 118, align="center")

        # Artificial Horizon / Pitch & Roll Tilting Graphic
        h_cx, h_cy, h_r = 320, 222, 36
        self.fill_circle(h_cx, h_cy, h_r, 12, 16, 26)
        self.draw_circle(h_cx, h_cy, h_r, 58, 72, 108, thickness=2)
        pitch_deg = -self.ry * 15.0
        roll_deg = self.rx * 15.0
        roll_rad = math.radians(roll_deg)
        pitch_offset = int((-self.ry) * 18)
        lx1 = h_cx - int(math.cos(roll_rad) * 26)
        ly1 = h_cy + pitch_offset - int(math.sin(roll_rad) * 26)
        lx2 = h_cx + int(math.cos(roll_rad) * 26)
        ly2 = h_cy + pitch_offset + int(math.sin(roll_rad) * 26)
        self.draw_line(lx1, ly1, lx2, ly2, 0, 230, 118)
        self.fill_circle(h_cx, h_cy + pitch_offset, 4, 0, 229, 255)

        self.render_text(f"Pose X:{ix:.0f} Y:{iy:.1f} Z:{iz:.0f}", 320, 268, self.font_mono, 185, 200, 225, align="center")
        self.render_text(f"Servo Speed: {spd:.0f} deg/s", 320, 286, self.font_mono, 0, 229, 255, align="center")

        # [X] Emergency Stop Box
        estop_active = (time.time() < self.estop_flash_until) or self.buttons["X"]
        self.draw_interactive_button(
            234,
            310,
            172,
            34,
            "[X] EMERGENCY STOP",
            active=estop_active,
            active_bg=(255, 50, 50),
            active_fg=(255, 255, 255),
            idle_bg=(65, 22, 28),
            font=self.font_label,
        )

        # Reserved A, B, Y Indicator Pills
        self.render_text("Reserved:", 236, 362, self.font_small, 135, 150, 175)
        for idx, r_key in enumerate(("A", "B", "Y")):
            bx = 304 + idx * 36
            self.draw_interactive_button(
                bx,
                354,
                30,
                26,
                r_key,
                active=self.buttons[r_key],
                active_bg=(255, 214, 0),
                idle_bg=(28, 34, 52),
                font=self.font_small,
            )

        # Right Stick Panel (x=426..626)
        self.fill_rect(426, 154, 200, 248, 18, 22, 34)
        self.draw_rect(426, 154, 200, 248, 42, 54, 82)
        self.render_text("RIGHT STICK (PITCH & ROLL)", 526, 164, self.font_small, 0, 230, 118, align="center")

        self.draw_radar_gauge(526, 246, 56, self.rx, self.ry, (0, 230, 118))
        self.render_text(f"PITCH: {pitch_deg:+5.1f} deg", 526, 320, self.font_mono, 210, 225, 245, align="center")
        self.render_text(f"ROLL : {roll_deg:+5.1f} deg", 526, 344, self.font_mono, 210, 225, 245, align="center")

    def draw_radar_gauge(self, cx, cy, radius, nx, ny, accent):
        moved = (abs(nx) > 0.05) or (abs(ny) > 0.05)
        self.fill_circle(cx, cy, radius, 12, 15, 24)
        border = accent if moved else (55, 68, 98)
        self.draw_circle(cx, cy, radius, border[0], border[1], border[2], thickness=2)
        self.draw_line(cx - radius + 6, cy, cx + radius - 6, cy, 34, 42, 64)
        self.draw_line(cx, cy - radius + 6, cx, cy + radius - 6, 34, 42, 64)

        max_t = radius - 14
        px = int(cx + nx * max_t)
        py = int(cy + ny * max_t)
        if moved:
            self.draw_line(cx, cy, px, py, accent[0], accent[1], accent[2])
        p_col = accent if moved else (46, 58, 88)
        self.fill_circle(px, py, 12, p_col[0], p_col[1], p_col[2])
        self.draw_circle(px, py, 12, 255, 255, 255, thickness=2)

    # -------------------------------------------------------------------------
    # Page 2: STAND POSE DEFAULT POSITIONS
    # -------------------------------------------------------------------------
    def draw_pose_page(self):
        self.fill_rect(14, 70, SCREEN_W - 28, 28, 36, 28, 16)
        self.draw_rect(14, 70, SCREEN_W - 28, 28, 255, 171, 0)
        self.render_text(
            "ROBOT CONTROLS DISABLED — Move Mouse with Left Stick + Hold (A) to Drag Sliders",
            SCREEN_W // 2,
            84,
            self.font_small,
            255,
            214,
            0,
            align="center_both",
        )

        with self.robot.lock:
            ix, iy, iz = self.robot.init_x, self.robot.init_y, self.robot.init_z
            sh, sl = self.robot.step_height, self.robot.stride_length

        sliders = [
            ("Initial X (Forward/Back Offset)", ix, -50.0, 50.0, "mm", "{:+.1f}", (0, 229, 255), self._set_init_x),
            ("Initial Y (Lateral Coxa Spread)", iy, 5.0, 55.0, "mm", "{:.1f}", (0, 229, 255), self._set_init_y),
            ("Initial Z (Standing Height)", iz, -135.0, -45.0, "mm", "{:.1f}", (0, 229, 255), self._set_init_z),
            ("Gait Step Lift Height", sh, 5.0, 35.0, "mm", "{:.0f}", (0, 230, 118), self._set_step_h),
            ("Gait Stride Length", sl, 5.0, 50.0, "mm", "{:.0f}", (0, 230, 118), self._set_stride),
        ]

        for idx, (title, val, min_v, max_v, unit, fmt, col, setter) in enumerate(sliders):
            ry = 106 + idx * 48
            self.draw_slider_row(
                14,
                ry,
                SCREEN_W - 28,
                42,
                title,
                val,
                min_v,
                max_v,
                unit,
                fmt=fmt,
                focused=(self.pose_focus_idx == idx),
                accent=col,
                on_change=setter,
            )

        # Bottom Buttons: Reset Defaults & Save to Flash
        by = 356
        self.draw_interactive_button(
            14,
            by,
            296,
            40,
            "RESET DEFAULT STAND POSE (15, 26.5, -95)",
            focused=(self.pose_focus_idx == 5),
            active_bg=(255, 171, 0),
            font=self.font_label,
            on_click=self._reset_default_pose,
        )
        self.draw_interactive_button(
            330,
            by,
            296,
            40,
            "SAVE POSE TO ROBOT FLASH",
            active=True,
            focused=(self.pose_focus_idx == 6),
            active_bg=(0, 230, 118),
            font=self.font_label,
            on_click=self._save_pose_flash,
        )

    def _set_init_x(self, v):
        with self.robot.lock:
            self.robot.init_x = round(max(-50.0, min(50.0, v)), 1)
        self.robot.queue_pose_update(save=False)

    def _set_init_y(self, v):
        with self.robot.lock:
            self.robot.init_y = round(max(5.0, min(55.0, v)), 1)
        self.robot.queue_pose_update(save=False)

    def _set_init_z(self, v):
        with self.robot.lock:
            self.robot.init_z = round(max(-135.0, min(-45.0, v)), 1)
        self.robot.queue_pose_update(save=False)

    def _set_step_h(self, v):
        with self.robot.lock:
            self.robot.step_height = round(max(5.0, min(35.0, v)), 0)
        self.robot.queue_pose_update(save=False)

    def _set_stride(self, v):
        with self.robot.lock:
            self.robot.stride_length = round(max(5.0, min(50.0, v)), 0)
        self.robot.queue_pose_update(save=False)

    def _reset_default_pose(self):
        with self.robot.lock:
            self.robot.init_x = 15.0
            self.robot.init_y = 26.5
            self.robot.init_z = -95.0
            self.robot.step_height = 20.0
            self.robot.stride_length = 28.0
        self.robot.queue_pose_update(save=True)
        self.show_toast("Stand Pose Reset to Defaults (15, 26.5, -95)")

    def _save_pose_flash(self):
        self.robot.queue_pose_update(save=True)
        self.show_toast("Stand Pose Saved to ESP32 NVS Flash!")

    # -------------------------------------------------------------------------
    # Page 3: SPLIT TRAVEL SPEED & CONSTANT AIR TIME
    # -------------------------------------------------------------------------
    def draw_speed_page(self):
        with self.robot.lock:
            stance_spd = self.robot.servo_speed
            swing_spd = self.robot.swing_speed
            air_ms = self.robot.swing_time_ms
            duty = self.robot.swing_duty

        self.draw_slider_row(
            14, 72, SCREEN_W - 28, 42,
            "Walk / Push Speed (Stance)", stance_spd, 60.0, 800.0, "deg/s", fmt="{:.0f}",
            focused=(self.speed_focus_idx == 0), accent=(0, 229, 255), on_change=self.set_servo_speed,
        )
        self.draw_slider_row(
            14, 120, SCREEN_W - 28, 42,
            "Fast Arch / Swing Speed", swing_spd, 60.0, 800.0, "deg/s", fmt="{:.0f}",
            focused=(self.speed_focus_idx == 1), accent=(255, 171, 0), on_change=self.set_swing_speed,
        )
        self.draw_slider_row(
            14, 168, SCREEN_W - 28, 42,
            "Fixed Air Time (Const Arch)", air_ms, 80.0, 450.0, "ms", fmt="{:.0f}",
            focused=(self.speed_focus_idx == 2), accent=(236, 72, 153), on_change=self.set_swing_time_ms,
        )
        self.draw_slider_row(
            14, 216, SCREEN_W - 28, 42,
            "Max Trot Arch Ratio", duty * 100.0, 20.0, 50.0, "% Air", fmt="{:.0f}",
            focused=(self.speed_focus_idx == 3), accent=(0, 230, 118), on_change=lambda v: self.set_swing_duty(v / 100.0),
        )

        # 4 Compact One-Row Presets + Save (y=266..302)
        presets = [
            ("Safe 180/300", 180.0, 300.0, 260.0, 0.35, (120, 144, 156)),
            ("MG996R 300/450", 300.0, 450.0, 200.0, 0.35, (0, 229, 255)),
            ("Fast 350/520", 350.0, 520.0, 170.0, 0.32, (0, 230, 118)),
            ("MG90S 550/750", 550.0, 750.0, 130.0, 0.30, (255, 171, 0)),
        ]
        pw = (SCREEN_W - 28 - 18) // 4
        for idx, (label, p_st, p_sw, p_ms, p_du, col) in enumerate(presets):
            bx = 14 + idx * (pw + 6)
            is_act = (abs(stance_spd - p_st) < 10.0) and (abs(swing_spd - p_sw) < 15.0)
            self.draw_interactive_button(
                bx, 268, pw, 36, label, active=is_act, active_bg=col, font=self.font_small,
                on_click=lambda st=p_st, sw=p_sw, ms=p_ms, du=p_du, lbl=label: self._apply_speed_preset(st, sw, ms, du, lbl),
            )

        # Save Button + Telemetry Box (y=314..400)
        self.draw_interactive_button(
            14, 312, SCREEN_W - 28, 30,
            "SAVE SPEED & CONSTANT AIR TIME TO ROBOT FLASH",
            active=True, active_bg=(0, 230, 118), font=self.font_small,
            on_click=lambda: (self.robot.queue_pose_update(save=True), self.show_toast("Speed & Air Time Saved to Flash!")),
        )
        self.fill_rect(14, 348, SCREEN_W - 28, 52, 18, 22, 34)
        self.draw_rect(14, 348, SCREEN_W - 28, 52, 42, 54, 82)
        overlap_pct = max(0, int(round((0.50 - duty) * 200.0)))
        self.render_text(
            f"Fixed Air Time: {air_ms:.0f} ms (Stays constant even at low throttle!)",
            24, 357, self.font_mono, 236, 72, 153,
        )
        self.render_text(
            f"Push:{stance_spd:.0f} deg/s  |  Arch:{swing_spd:.0f} deg/s  |  4-Foot Overlap: {overlap_pct}%",
            24, 378, self.font_mono, 0, 229, 255,
        )

    def _apply_speed_preset(self, stance_spd, swing_spd, air_ms, duty, label):
        with self.robot.lock:
            self.robot.servo_speed = stance_spd
            self.robot.swing_speed = swing_spd
            self.robot.swing_time_ms = air_ms
            self.robot.swing_duty = duty
        self.robot.queue_pose_update(save=True)
        self.show_toast(f"Saved Preset: {label} ({air_ms:.0f}ms air)")

    # -------------------------------------------------------------------------
    # Page 4: EASING CURVES & LIVE ANIMATED GRAPHS
    # -------------------------------------------------------------------------
    def draw_ease_page(self):
        with self.robot.lock:
            curve = self.robot.swing_curve
            air_ms = self.robot.swing_time_ms
            in_ease = self.robot.input_ease

        # --- LEFT SIDE: Dual Live Animated Easing Graphs (x=14..334, y=70..400) ---
        gx, gw = 14, 320

        # 1. TOP GRAPH: Foot Swing Arch Trajectory X(s) & Z(s) + Animated Foot Dot (y=70..232)
        g1y, g1h = 70, 162
        self.fill_rect(gx, g1y, gw, g1h, 10, 14, 24)
        self.draw_rect(gx, g1y, gw, g1h, 45, 58, 88)
        self.render_text("FOOT ARCH: X(Cyan) & Z(Green)", gx + 8, g1y + 6, self.font_small, 0, 229, 255)

        px0, py0 = gx + 14, g1y + 24
        pw, ph = gw - 28, g1h - 46
        self.fill_rect(px0, py0, pw, ph, 14, 18, 30)
        self.draw_rect(px0, py0, pw, ph, 34, 44, 68)
        # Grid midlines
        self.draw_line(px0 + pw // 2, py0, px0 + pw // 2, py0 + ph, 26, 34, 52)
        self.draw_line(px0, py0 + ph // 2, px0 + pw, py0 + ph // 2, 26, 34, 52)

        # Plot X(s) (Cyan) and Z(s) (Green)
        steps = 48
        prev_x_pt = None
        prev_z_pt = None
        for i in range(steps + 1):
            s = i / float(steps)
            sx, sz = self.eval_swing_curve(curve, s)
            cx_pt = px0 + int(s * pw)
            cy_x = py0 + ph - 4 - int(sx * (ph - 8))
            cy_z = py0 + ph - 4 - int(sz * (ph - 8))
            if prev_x_pt is not None:
                self.draw_thick_line(prev_x_pt[0], prev_x_pt[1], cx_pt, cy_x, 2, 56, 189, 248)
                self.draw_thick_line(prev_z_pt[0], prev_z_pt[1], cx_pt, cy_z, 2, 34, 197, 94)
            prev_x_pt = (cx_pt, cy_x)
            prev_z_pt = (cx_pt, cy_z)

        # Live Animated Yellow Foot Dot tracing actual Air Time (ms) with 350ms stance pause
        cycle_s = (air_ms + 350.0) / 1000.0
        t_in_cycle = time.time() % cycle_s
        s_anim = min(1.0, (t_in_cycle * 1000.0) / max(40.0, air_ms))
        ax, az = self.eval_swing_curve(curve, s_anim)
        dot_x = px0 + int(ax * pw)
        dot_y = py0 + ph - 4 - int(az * (ph - 8))
        self.fill_circle(dot_x, dot_y, 6, 250, 204, 21)
        self.draw_circle(dot_x, dot_y, 6, 255, 255, 255, thickness=1)

        self.render_text(
            f"Dot speed = {air_ms:.0f}ms Air  |  {self.CURVE_NAMES[curve]}",
            gx + gw // 2, g1y + g1h - 14, self.font_small, 250, 204, 21, align="center",
        )

        # 2. BOTTOM GRAPH: Joystick / Tilt Step Response 0 -> 100% over 500ms (y=240..400)
        g2y, g2h = 240, 160
        self.fill_rect(gx, g2y, gw, g2h, 10, 14, 24)
        self.draw_rect(gx, g2y, gw, g2h, 45, 58, 88)
        self.render_text("JOYSTICK RAMP (0->100% / 500ms)", gx + 8, g2y + 6, self.font_small, 192, 132, 252)

        p2x, p2y = gx + 14, g2y + 24
        p2w, p2h = gw - 28, g2h - 46
        self.fill_rect(p2x, p2y, p2w, p2h, 14, 18, 30)
        self.draw_rect(p2x, p2y, p2w, p2h, 34, 44, 68)
        # Target 100% line near top
        self.draw_line(p2x, p2y + 8, p2x + p2w, p2y + 8, 70, 82, 110)

        alpha = 1.0 - max(0.0, min(1.0, in_ease)) * 0.88
        val = 0.0
        rise_ms = 20
        prev_r = None
        for k in range(26):
            rx_pt = p2x + int((k / 25.0) * p2w)
            ry_pt = p2y + p2h - 4 - int(val * (p2h - 12))
            if prev_r is not None:
                self.draw_thick_line(prev_r[0], prev_r[1], rx_pt, ry_pt, 2, 168, 85, 247)
            prev_r = (rx_pt, ry_pt)
            if val < 0.95:
                rise_ms = (k + 1) * 20
            val += (1.0 - val) * alpha

        if in_ease <= 0.01:
            rise_ms = 20
        self.render_text(
            f"Smooth: {int(round(in_ease*100))}%  |  95% Rise: ~{rise_ms} ms",
            gx + gw // 2, g2y + g2h - 14, self.font_small, 192, 132, 252, align="center",
        )

        # --- RIGHT SIDE: Curve Selector & Easing Sliders (x=342..626, y=70..400) ---
        rx = 342
        rw = SCREEN_W - 14 - rx
        self.render_text("SELECT SWING ARCH CURVE", rx + rw // 2, 72, self.font_small, 165, 180, 205, align="center")

        for idx, cname in enumerate(self.CURVE_NAMES):
            by = 90 + idx * 34
            is_sel = (curve == idx)
            self.draw_interactive_button(
                rx, by, rw, 29, cname,
                active=is_sel,
                focused=(self.ease_focus_idx == idx),
                active_bg=(0, 229, 255) if idx > 0 else (148, 163, 184),
                font=self.font_small,
                on_click=lambda c_i=idx: self.set_swing_curve(c_i),
            )

        # Slider 1: Joystick / Tilt Easing (0..100%)
        sy1 = 266
        self.fill_rect(rx, sy1, rw, 42, 18, 22, 34)
        b1 = (255, 214, 0) if self.ease_focus_idx == 5 else (42, 54, 82)
        self.draw_rect(rx, sy1, rw, 42, b1[0], b1[1], b1[2], thickness=(2 if self.ease_focus_idx == 5 else 1))
        self.draw_compact_calib_slider(
            rx + 8, sy1 + 11, rw - 16, 20, "Joy%", in_ease * 100.0, 0.0, 100.0, "{:.0f}%",
            focused=(self.ease_focus_idx == 5), accent=(168, 85, 247),
            on_change=lambda v: self.set_input_ease(v / 100.0),
        )

        # Slider 2: Fixed Air Time (80..450 ms)
        sy2 = 314
        self.fill_rect(rx, sy2, rw, 42, 18, 22, 34)
        b2 = (255, 214, 0) if self.ease_focus_idx == 6 else (42, 54, 82)
        self.draw_rect(rx, sy2, rw, 42, b2[0], b2[1], b2[2], thickness=(2 if self.ease_focus_idx == 6 else 1))
        self.draw_compact_calib_slider(
            rx + 8, sy2 + 11, rw - 16, 20, "Air", air_ms, 80.0, 450.0, "{:.0f}ms",
            focused=(self.ease_focus_idx == 6), accent=(236, 72, 153),
            on_change=self.set_swing_time_ms,
        )

        # Save Easing Button
        self.draw_interactive_button(
            rx, 364, rw, 36, "SAVE EASING TO FLASH",
            active=True, active_bg=(0, 230, 118), font=self.font_small,
            on_click=lambda: (self.robot.queue_pose_update(save=True), self.show_toast("Easing Curve & Air Time Saved to Flash!")),
        )

    # -------------------------------------------------------------------------
    # Page 4: 12-SERVO CALIBRATION
    # -------------------------------------------------------------------------
    def draw_calib_page(self):
        # Leg Tabs Row (L1/R1 or Mouse Click)
        leg_titles = [
            "FL (Front-Left)",
            "FR (Front-Right)",
            "RL (Rear-Left)",
            "RR (Rear-Right)",
        ]
        tab_w = (SCREEN_W - 28 - 12) // 4
        for l_idx, l_name in enumerate(leg_titles):
            lx = 14 + l_idx * (tab_w + 4)
            self.draw_interactive_button(
                lx,
                70,
                tab_w,
                28,
                l_name,
                active=(self.calib_leg_idx == l_idx),
                active_bg=(255, 171, 0),
                font=self.font_small,
                on_click=lambda idx=l_idx: setattr(self, "calib_leg_idx", idx),
            )

        joint_names = ["COXA (Hip)", "FEMUR (Bottom)", "TIBIA (Top)"]
        for j_idx in range(3):
            cy = 104 + j_idx * 86
            self.fill_rect(14, cy, SCREEN_W - 28, 80, 18, 22, 34)
            self.draw_rect(14, cy, SCREEN_W - 28, 80, 42, 54, 82)

            with self.robot.lock:
                jd = dict(self.robot.legs[self.calib_leg_idx][j_idx])

            # Left Header: Joint Name & PCA Pin + Invert Toggle
            self.render_text(
                f"{joint_names[j_idx]} [Pin {jd['pin']}]",
                24,
                cy + 8,
                self.font_label,
                0,
                229,
                255,
            )

            # Invert Toggle Button & 90-deg Center Button & 0-offset Button
            self.draw_interactive_button(
                200,
                cy + 5,
                84,
                22,
                f"INV: {'ON' if jd['invert'] else 'OFF'}",
                active=jd["invert"],
                active_bg=(255, 64, 129),
                active_fg=(255, 255, 255),
                font=self.font_small,
                on_click=lambda j=j_idx: self._toggle_joint_invert(j),
            )
            self.draw_interactive_button(
                292,
                cy + 5,
                78,
                22,
                "Test 90°",
                active=(abs(jd["angle"] - 90.0) < 0.5),
                active_bg=(0, 229, 255),
                font=self.font_small,
                on_click=lambda j=j_idx: self._set_joint_angle(j, 90.0),
            )
            self.draw_interactive_button(
                378,
                cy + 5,
                78,
                22,
                "Trim 0°",
                active=(abs(jd["offset"]) < 0.2),
                active_bg=(0, 230, 118),
                font=self.font_small,
                on_click=lambda j=j_idx: self._set_joint_offset(j, 0.0),
            )
            self.render_text(
                f"PWM:{jd['minUs']}-{jd['maxUs']}",
                614,
                cy + 8,
                self.font_small,
                145,
                160,
                185,
                align="right",
            )

            # Slider 1: Raw Test Angle (0..180 deg)
            self.draw_compact_calib_slider(
                24,
                cy + 31,
                286,
                20,
                "Test",
                jd["angle"],
                0.0,
                180.0,
                "{:.0f}°",
                focused=(self.calib_focus_idx == j_idx * 2),
                accent=(0, 229, 255),
                on_change=lambda v, j=j_idx: self._set_joint_angle(j, v),
            )

            # Slider 2: Trim Offset (-90..+90 deg)
            self.draw_compact_calib_slider(
                326,
                cy + 31,
                288,
                20,
                "Trim",
                jd["offset"],
                -90.0,
                90.0,
                "{:+.1f}°",
                focused=(self.calib_focus_idx == j_idx * 2 + 1),
                accent=(0, 230, 118),
                on_change=lambda v, j=j_idx: self._set_joint_offset(j, v),
            )

            # Fine step buttons (-) and (+) for Test Angle and Trim Offset
            self.draw_interactive_button(
                24, cy + 54, 42, 20, "-1°", font=self.font_small,
                on_click=lambda j=j_idx, cur=jd["angle"]: self._set_joint_angle(j, cur - 1.0)
            )
            self.draw_interactive_button(
                70, cy + 54, 42, 20, "+1°", font=self.font_small,
                on_click=lambda j=j_idx, cur=jd["angle"]: self._set_joint_angle(j, cur + 1.0)
            )
            self.draw_interactive_button(
                326, cy + 54, 46, 20, "-0.5°", font=self.font_small,
                on_click=lambda j=j_idx, cur=jd["offset"]: self._set_joint_offset(j, cur - 0.5)
            )
            self.draw_interactive_button(
                376, cy + 54, 46, 20, "+0.5°", font=self.font_small,
                on_click=lambda j=j_idx, cur=jd["offset"]: self._set_joint_offset(j, cur + 0.5)
            )

        # Bottom Action Row
        self.draw_interactive_button(
            14,
            366,
            296,
            34,
            "ALL 12 SERVOS -> 90° ZERO POSE",
            active_bg=(0, 229, 255),
            font=self.font_label,
            on_click=self._all_servos_90,
        )
        self.draw_interactive_button(
            330,
            366,
            296,
            34,
            "SAVE CALIBRATION TO FLASH",
            active=True,
            active_bg=(0, 230, 118),
            font=self.font_label,
            on_click=lambda: (self.robot.save_calib_flash_async(), self.show_toast("All 12 Servo Calibrations Saved to Flash!")),
        )

    def draw_compact_calib_slider(
        self, x, y, w, h, label, val, min_v, max_v, fmt, focused, accent, on_change
    ):
        self.render_text(label, x, y + h // 2, self.font_small, 175, 190, 215, align="left")
        tx = x + 38
        tw = w - 96
        ty = y + h // 2 - 4
        th = 8

        self.fill_rect(tx, ty, tw, th, 11, 14, 22)
        border = (255, 214, 0) if focused else (58, 72, 104)
        self.draw_rect(tx, ty, tw, th, border[0], border[1], border[2])

        ratio = max(0.0, min(1.0, (val - min_v) / max(1e-6, (max_v - min_v))))
        fill_w = int(tw * ratio)
        if fill_w > 0:
            self.fill_rect(tx, ty, fill_w, th, accent[0], accent[1], accent[2])

        kx = int(tx + fill_w)
        ky = y + h // 2
        self.fill_circle(kx, ky, 6, 255, 255, 255)
        self.draw_circle(kx, ky, 6, accent[0], accent[1], accent[2], thickness=2)

        self.render_text(fmt.format(val), x + w, y + h // 2, self.font_mono, accent[0], accent[1], accent[2], align="right")

        def handle_drag(mx, my):
            r = max(0.0, min(1.0, (mx - tx) / float(max(1, tw))))
            on_change(min_v + r * (max_v - min_v))

        self.register_hotspot(tx - 8, y, tw + 16, h, on_click=lambda: handle_drag(self.mouse_x, self.mouse_y), on_drag=handle_drag)

    def _toggle_joint_invert(self, j_idx):
        with self.robot.lock:
            jd = self.robot.legs[self.calib_leg_idx][j_idx]
            jd["invert"] = not jd["invert"]
        self.robot.queue_calib_update(self.calib_leg_idx, j_idx, raw_mode=False)

    def _set_joint_angle(self, j_idx, val):
        with self.robot.lock:
            jd = self.robot.legs[self.calib_leg_idx][j_idx]
            jd["angle"] = round(max(0.0, min(180.0, val)), 0)
        self.robot.queue_calib_update(self.calib_leg_idx, j_idx, raw_mode=True)

    def _set_joint_offset(self, j_idx, val):
        with self.robot.lock:
            jd = self.robot.legs[self.calib_leg_idx][j_idx]
            jd["offset"] = round(max(-90.0, min(90.0, round(val * 2.0) / 2.0)), 1)
        self.robot.queue_calib_update(self.calib_leg_idx, j_idx, raw_mode=False)

    def _all_servos_90(self):
        with self.robot.lock:
            for l_i in range(4):
                for j_i in range(3):
                    self.robot.legs[l_i][j_i]["angle"] = 90.0
        self.robot.set_mode_async("CALIB", reset90=True)
        self.show_toast("All 12 Servos Commanded to 90° Zero Reference")

    # -------------------------------------------------------------------------
    # Page 5: 4-BAR LINKAGE GEOMETRY + LIVE GRAPHICAL SCHEMATIC
    # -------------------------------------------------------------------------
    def draw_linkage_page(self):
        with self.robot.lock:
            p = dict(self.robot.linkage)
            ix, iy, iz = self.robot.init_x, self.robot.init_y, self.robot.init_z

        # 1. Left Side: Live 2D Graphical 4-Bar Linkage Schematic (x=14..294, y=70..400)
        vx, vy, vw, vh = 14, 70, 280, 330
        self.fill_rect(vx, vy, vw, vh, 10, 14, 24)
        self.draw_rect(vx, vy, vw, vh, 45, 58, 88)
        self.render_text("4-BAR LIVE SCHEMATIC", vx + vw // 2, vy + 8, self.font_small, 0, 229, 255, align="center")

        # Solve Exact 3DOF + 4-Bar IK matching firmware solveLegIK(-initX, -L_p)
        l_yz = math.hypot(iy, iz)
        l_p = math.sqrt(max(1.0, l_yz * l_yz - p["coxa"] * p["coxa"]))
        foot_x = -ix
        foot_y = -l_p

        dist = math.hypot(foot_x, foot_y)
        min_leg = abs(p["femur"] - p["tibia"]) + 0.5
        max_leg = (p["femur"] + p["tibia"]) - 0.5
        leg_ok = (min_leg <= dist <= max_leg)
        c_dist = max(min_leg, min(max_leg, dist))
        fx = foot_x * (c_dist / dist) if dist > 0.01 else 0.0
        fy = foot_y * (c_dist / dist) if dist > 0.01 else -c_dist

        alpha = math.atan2(fy, fx)
        cos_beta = (p["femur"] ** 2 + c_dist ** 2 - p["tibia"] ** 2) / max(1e-5, 2.0 * p["femur"] * c_dist)
        cos_beta = max(-1.0, min(1.0, cos_beta))
        theta_f = alpha + math.acos(cos_beta)

        kx = p["femur"] * math.cos(theta_f)
        ky = p["femur"] * math.sin(theta_f)
        theta_t = math.atan2(fy - ky, fx - kx)
        cx_pin = kx - p["cowbell"] * math.cos(theta_t)
        cy_pin = ky - p["cowbell"] * math.sin(theta_t)

        dx_rod = cx_pin - p["s2x"]
        dy_rod = cy_pin - p["s2y"]
        d_raw = math.hypot(dx_rod, dy_rod)
        min_d = abs(p["rod"] - p["horn"]) + 0.5
        max_d = (p["rod"] + p["horn"]) - 0.5
        rod_ok = (min_d <= d_raw <= max_d)
        d_clamped = max(min_d, min(max_d, d_raw))

        gamma = math.atan2(dy_rod, dx_rod)
        cos_phi = (p["horn"] ** 2 + d_clamped ** 2 - p["rod"] ** 2) / max(1e-5, 2.0 * p["horn"] * d_clamped)
        cos_phi = max(-1.0, min(1.0, cos_phi))
        theta_h = gamma + math.acos(cos_phi)

        hx = p["s2x"] + p["horn"] * math.cos(theta_h)
        hy = p["s2y"] + p["horn"] * math.sin(theta_h)

        # Map mm -> schematic box pixels
        scale = 1.18
        ox = vx + vw * 0.48
        oy = vy + 106

        def to_px(mm_x, mm_y):
            px = max(vx + 6, min(vx + vw - 6, ox + mm_x * scale))
            py = max(vy + 24, min(vy + vh - 60, oy - mm_y * scale))
            return int(px), int(py)

        # Background grid lines
        for g in (-80, -40, 0, 40, 80):
            gx, _ = to_px(g, 0)
            self.draw_line(gx, vy + 24, gx, vy + vh - 60, 22, 28, 44)
        for g in (-120, -80, -40, 0, 40):
            _, gy = to_px(0, g)
            self.draw_line(vx + 6, gy, vx + vw - 6, gy, 22, 28, 44)

        p_s1 = to_px(0.0, 0.0)
        p_s2 = to_px(p["s2x"], p["s2y"])
        p_k = to_px(kx, ky)
        p_f = to_px(fx, fy)
        p_c = to_px(cx_pin, cy_pin)
        p_h = to_px(hx, hy)

        # Ground reference line at foot height
        self.draw_line(vx + 8, p_f[1], vx + vw - 8, p_f[1], 56, 72, 102)
        # Chassis S1 -> S2 link
        self.draw_line(p_s1[0], p_s1[1], p_s2[0], p_s2[1], 110, 125, 155)

        # Draw the 5 Physical Bars (Thick colored vectors)
        self.draw_thick_line(p_s1[0], p_s1[1], p_k[0], p_k[1], 5, 56, 189, 248)     # Femur (Cyan)
        self.draw_thick_line(p_k[0], p_k[1], p_f[0], p_f[1], 5, 34, 197, 94)        # Tibia (Green)
        self.draw_thick_line(p_k[0], p_k[1], p_c[0], p_c[1], 4, 249, 115, 22)       # Cowbell (Orange)
        self.draw_thick_line(p_s2[0], p_s2[1], p_h[0], p_h[1], 4, 236, 72, 153)     # Horn (Pink)
        self.draw_thick_line(p_h[0], p_h[1], p_c[0], p_c[1], 3, 245, 158, 11)       # Pushrod (Amber)

        # Draw Joint Pins
        self.fill_circle(p_s1[0], p_s1[1], 6, 56, 189, 248)
        self.fill_circle(p_s2[0], p_s2[1], 6, 236, 72, 153)
        self.fill_circle(p_k[0], p_k[1], 4, 230, 235, 245)
        self.fill_circle(p_c[0], p_c[1], 4, 249, 115, 22)
        self.fill_circle(p_h[0], p_h[1], 4, 245, 158, 11)
        self.fill_circle(p_f[0], p_f[1], 5, 34, 197, 94)

        self.render_text("S1", p_s1[0] - 16, p_s1[1] - 6, self.font_small, 56, 189, 248)
        self.render_text("S2", p_s2[0] + 8, p_s2[1] - 6, self.font_small, 236, 72, 153)
        self.render_text("F", p_f[0] + 8, p_f[1] - 6, self.font_small, 34, 197, 94)

        # Color Legend & IK Telemetry inside Bottom of Schematic Box
        self.draw_line(vx + 6, vy + vh - 58, vx + vw - 6, vy + vh - 58, 38, 48, 72)
        fem_deg = 180.0 + math.degrees(theta_f)
        tib_deg = 45.0 + math.degrees(theta_h)
        st_ok = leg_ok and rod_ok
        st_col = (0, 230, 118) if st_ok else (255, 82, 82)
        st_txt = "IK OK" if st_ok else "BIND/LIMIT!"
        self.render_text(f"Fem:{fem_deg:5.1f}  Tib:{tib_deg:5.1f}  [{st_txt}]", vx + vw // 2, vy + vh - 48, self.font_mono, st_col[0], st_col[1], st_col[2], align="center")
        self.render_text("Cyan:Femur  Grn:Tibia  Org:Cowbell", vx + vw // 2, vy + vh - 30, self.font_small, 170, 185, 210, align="center")
        self.render_text("Pink:Horn   Amb:Rod    S1/S2:Servos", vx + vw // 2, vy + vh - 16, self.font_small, 170, 185, 210, align="center")

        # 2. Right Side: 8 Editable 4-Bar Dimension Sliders (x=302..626, y=70..360)
        bar_specs = [
            ("Femur", "femur", 40.0, 140.0, "{:.1f}", (56, 189, 248), 1),
            ("Tibia", "tibia", 40.0, 150.0, "{:.1f}", (34, 197, 94), 1),
            ("Horn", "horn", 10.0, 50.0, "{:.1f}", (236, 72, 153), 1),
            ("Rod", "rod", 40.0, 160.0, "{:.1f}", (245, 158, 11), 1),
            ("Cowbl", "cowbell", 15.0, 80.0, "{:.1f}", (249, 115, 22), 1),
            ("Coxa", "coxa", 10.0, 50.0, "{:.2f}", (148, 163, 184), 2),
            ("S2_X", "s2x", -50.0, 50.0, "{:+.1f}", (236, 72, 153), 1),
            ("S2_Y", "s2y", -50.0, 50.0, "{:+.1f}", (236, 72, 153), 1),
        ]

        rx = 302
        rw = SCREEN_W - 14 - rx
        for idx, (lbl, key, mn, mx, fmt, col, dec) in enumerate(bar_specs):
            ry = 70 + idx * 36
            self.fill_rect(rx, ry, rw, 32, 18, 22, 34)
            bcol = (255, 214, 0) if self.linkage_focus_idx == idx else (42, 54, 82)
            self.draw_rect(rx, ry, rw, 32, bcol[0], bcol[1], bcol[2], thickness=(2 if self.linkage_focus_idx == idx else 1))
            self.draw_compact_calib_slider(
                rx + 8,
                ry + 6,
                rw - 16,
                20,
                lbl,
                p[key],
                mn,
                mx,
                fmt,
                focused=(self.linkage_focus_idx == idx),
                accent=col,
                on_change=lambda v, k=key, lo=mn, hi=mx, d=dec: self.set_linkage_param(k, v, lo, hi, d),
            )

        # Bottom Action Buttons under Right Sliders
        self.draw_interactive_button(
            rx,
            364,
            154,
            36,
            "RESET DEFAULTS",
            focused=(self.linkage_focus_idx == 8),
            active_bg=(255, 171, 0),
            font=self.font_small,
            on_click=self._reset_linkage_defaults,
        )
        self.draw_interactive_button(
            rx + 162,
            364,
            rw - 162,
            36,
            "SAVE TO FLASH",
            active=True,
            focused=(self.linkage_focus_idx == 9),
            active_bg=(0, 230, 118),
            font=self.font_small,
            on_click=self._save_linkage_flash,
        )

    def _reset_linkage_defaults(self):
        with self.robot.lock:
            self.robot.linkage = {
                "coxa": 26.53,
                "femur": 80.0,
                "tibia": 88.0,
                "horn": 26.0,
                "rod": 100.0,
                "cowbell": 45.1,
                "s2x": 20.0,
                "s2y": 20.0,
            }
        self.robot.queue_linkage_update(save=True)
        self.show_toast("4-Bar Linkage Reset to Default Dimensions!")

    def _save_linkage_flash(self):
        self.robot.queue_linkage_update(save=True)
        self.show_toast("4-Bar Linkage Dimensions Saved to Flash!")

    # -------------------------------------------------------------------------
    # Footer & Virtual Mouse Cursor Renderer
    # -------------------------------------------------------------------------
    def draw_footer(self):
        # Toast Notification Banner (if active)
        if time.time() < self.toast_until and self.toast_msg:
            self.fill_rect(14, 408, SCREEN_W - 28, 28, 0, 80, 105)
            self.draw_rect(14, 408, SCREEN_W - 28, 28, 0, 229, 255)
            self.render_text(self.toast_msg, SCREEN_W // 2, 422, self.font_label, 255, 255, 255, align="center_both")
        else:
            self.fill_rect(14, 408, SCREEN_W - 28, 28, 16, 20, 32)
            self.draw_rect(14, 408, SCREEN_W - 28, 28, 36, 45, 70)
            with self.robot.lock:
                s_msg = self.robot.status_msg
            self.render_text(f"STATUS: {s_msg}", 24, 422, self.font_small, 160, 178, 205, align="left")

        # Bottom Legend Bar (y=442..480)
        self.fill_rect(0, 442, SCREEN_W, 38, 18, 22, 34)
        self.draw_line(0, 442, SCREEN_W, 442, 45, 58, 88)

        if self.current_page == self.PAGE_MAIN:
            legend = "[SELECT] Next Page  |  [D-Pad] Highlight + [START] Toggle  |  [L1/L2/R2/R1] Mode  |  [X] E-STOP"
        else:
            legend = "[SELECT] Next Page  |  [L-Stick] Move Mouse + [A] Click/Drag  |  [D-Pad] Step/Adjust  |  [X] E-STOP"
        self.render_text(legend, SCREEN_W // 2, 461, self.font_small, 185, 200, 225, align="center_both")

    def draw_virtual_mouse(self):
        if self.current_page == self.PAGE_MAIN:
            return
        mx, my = int(self.mouse_x), int(self.mouse_y)
        col = (0, 230, 118) if self.mouse_down else (255, 214, 0)

        # Outer targeting ring + pointer triangle
        self.draw_circle(mx, my, 10, col[0], col[1], col[2], thickness=2)
        self.fill_circle(mx, my, 3, 255, 255, 255)
        self.draw_line(mx - 14, my, mx - 5, my, col[0], col[1], col[2])
        self.draw_line(mx + 5, my, mx + 14, my, col[0], col[1], col[2])
        self.draw_line(mx, my - 14, mx, my - 5, col[0], col[1], col[2])
        self.draw_line(mx, my + 5, mx, my + 14, col[0], col[1], col[2])

    def run(self):
        last_t = time.time()
        while self.running:
            now = time.time()
            dt = max(0.005, min(0.1, now - last_t))
            last_t = now

            self.poll_inputs(dt)
            if not self.running:
                break

            self.ui_hotspots.clear()
            self.fill_rect(0, 0, SCREEN_W, SCREEN_H, 12, 15, 24)

            self.draw_header_and_tabs()

            if self.current_page == self.PAGE_MAIN:
                self.draw_main_page()
            elif self.current_page == self.PAGE_POSE:
                self.draw_pose_page()
            elif self.current_page == self.PAGE_SPEED:
                self.draw_speed_page()
            elif self.current_page == self.PAGE_EASE:
                self.draw_ease_page()
            elif self.current_page == self.PAGE_CALIB:
                self.draw_calib_page()
            elif self.current_page == self.PAGE_LINKAGE:
                self.draw_linkage_page()

            self.draw_footer()
            self.draw_virtual_mouse()

            sdl.SDL_RenderPresent(self.rend)
            time.sleep(0.016)

        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
        for f in (self.font_title, self.font_btn, self.font_label, self.font_small, self.font_mono):
            if f:
                ttf.TTF_CloseFont(f)
        ttf.TTF_Quit()
        sdl.SDL_DestroyRenderer(self.rend)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()


if __name__ == "__main__":
    app = AskalBotControllerApp()
    app.run()

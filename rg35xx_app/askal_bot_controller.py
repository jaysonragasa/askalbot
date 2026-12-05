#!/usr/bin/env python3
"""
AskalBot 3DOF Robot Dog Controller for Anbernic RG35XX H (MustardOS / muOS)
Hardware-accelerated 640x480 SDL2 + SDL2_ttf + SDL2 Audio application.

Global Controls:
- SELECT: Cycle Pages (1. MAIN -> 2. BIND -> 3. POSE -> 4. SPEED -> 5. EASE -> 6. CALIB -> 7. 4-BAR)
- Both Sticks Down-In (1.5s) on Page 1: DJI-style ARM / DISARM with speaker chime
- F + START: Cleanly disarm, unbind, and close application
- X: Emergency Stop (hold X 1.2s = Instant Hard-Disarm PWM OFF)
"""

import os
import sys
import time
import math
import ctypes

# Ensure local askal_ui package is always discoverable regardless of working directory
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from askal_ui.constants import SCREEN_W, SCREEN_H, BTN_MAP
from askal_ui.sdl_gfx import sdl, SdlGfx
from askal_ui.audio import SoundFX
from askal_ui.device_battery import DeviceBattery
from askal_ui.wifi_manager import WifiManager
from askal_ui.robot_client import RobotClient
from askal_ui.pages import (
    MainPage,
    BindPage,
    LegPage,
    CalibPage,
    LinkagePage,
    DancePage,
    ConfPage,
    ScreenPage,
)


class AskalBotControllerApp:
    def __init__(self):
        self.gfx = SdlGfx(b"AskalBot Controller")
        self.sound = SoundFX(sdl)
        self.battery = DeviceBattery()
        self.wifi = WifiManager()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.robot = RobotClient()

        # Pluggable Pages (8 clean tabs: LEG=POSE/SPEED/EASE, DANCE=DANCE/IDLE, CONF=GEN/CONN, SCR=OLED)
        self.pages = [
            MainPage(),
            BindPage(),
            LegPage(),
            CalibPage(),
            LinkagePage(),
            DancePage(),
            ConfPage(),
            ScreenPage(),
        ]
        self.current_page_idx = 0

        self.running = True

        # Raw Controller States
        self.buttons = {k: False for k in BTN_MAP.values()}
        self.buttons.update({"UP": False, "DOWN": False, "LEFT": False, "RIGHT": False})
        self.prev_buttons = dict(self.buttons)
        self.lx = 0.0
        self.ly = 0.0
        self.rx = 0.0
        self.ry = 0.0

        # Shared App States
        self.march_in_place = False
        self.estop_flash_until = 0.0
        self.x_hold_time = 0.0
        self.x_hard_killed = False
        self.toast_msg = ""
        self.toast_until = 0.0
        self.mouse_down = False
        self.mouse_just_pressed = False
        self.last_dpad_time = 0.0

    @property
    def current_page(self):
        return self.pages[self.current_page_idx]

    def show_toast(self, msg, duration=1.8):
        self.toast_msg = msg
        self.toast_until = time.time() + duration

    def just_pressed(self, name):
        return self.buttons.get(name, False) and not self.prev_buttons.get(name, False)

    def switch_page(self, new_idx):
        old_page = self.current_page
        if hasattr(old_page, "on_leave"):
            old_page.on_leave(self)
        self.current_page_idx = new_idx % len(self.pages)
        # Safety lock: whenever leaving a robot-control page, immediately stop motion!
        if not self.current_page.allows_robot_control:
            self.march_in_place = False
            self.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)
        if isinstance(self.current_page, BindPage):
            self.robot.send_discovery_probe()

    # -------------------------------------------------------------------------
    # Input Polling & Routing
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
            self.wifi.restore_home_if_ap_sync(self.robot)
            self.robot.stop_and_close()
            self.running = False
            return

        # 2. Global Emergency Stop: Tap X = E-Stop STAND | Hold X 1.2s = Instant PWM Cut (Hard Disarm)
        if self.just_pressed("X"):
            self.march_in_place = False
            if hasattr(self.current_page, "on_leave"):
                self.current_page.on_leave(self)
            self.robot.emergency_stop()
            self.sound.play_estop()
            self.estop_flash_until = time.time() + 1.8
            self.show_toast("EMERGENCY STOP — Hold [X] 1.2s to Cut Servo PWM")

        if self.buttons["X"]:
            self.x_hold_time += dt
            if self.x_hold_time >= 1.2 and not self.x_hard_killed:
                self.x_hard_killed = True
                self.robot.set_armed_async(False, force=True)
                self.sound.play_disarmed()
                self.show_toast("HARD DISARM — ALL SERVO PWM CUT IMMEDIATELY!", duration=2.5)
        else:
            self.x_hold_time = 0.0
            self.x_hard_killed = False

        # 3. Page Switch: SELECT Button
        if self.just_pressed("SELECT"):
            self.switch_page(self.current_page_idx + 1)
            return

        # 4. Page-Specific Input & Virtual Mouse Handling
        page = self.current_page
        wants_mouse = getattr(page, "enable_virtual_mouse", not page.allows_robot_control)
        # Allow pages like 8. DANCE to temporarily yield L-Stick from mouse to body-lean posing
        lstick_for_mouse = wants_mouse and not getattr(page, "lstick_lean_mode", False)
        self.gfx.mouse_enabled = lstick_for_mouse

        now = time.time()
        dpad_ready = (now - self.last_dpad_time) >= 0.14
        dx = -1 if self.buttons["LEFT"] else (1 if self.buttons["RIGHT"] else 0)
        dy = -1 if self.buttons["UP"] else (1 if self.buttons["DOWN"] else 0)

        self.mouse_clicked_hotspot = False
        if not page.allows_robot_control:
            # Safety lock on settings pages
            self.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)

        if lstick_for_mouse:
            mouse_speed = 380.0
            self.gfx.mouse_x = max(6.0, min(SCREEN_W - 6.0, self.gfx.mouse_x + self.lx * mouse_speed * dt))
            self.gfx.mouse_y = max(6.0, min(SCREEN_H - 6.0, self.gfx.mouse_y + self.ly * mouse_speed * dt))

            if page.allows_robot_control:
                # On hybrid pages (e.g. 8. DANCE), keep L3 dedicated to Physical Live toggle!
                self.mouse_just_pressed = self.just_pressed("A")
                self.mouse_down = self.buttons["A"]
            else:
                self.mouse_just_pressed = self.just_pressed("A") or self.just_pressed("L3")
                self.mouse_down = self.buttons["A"] or self.buttons["L3"]

            if self.mouse_just_pressed:
                self.mouse_clicked_hotspot = bool(self.gfx.dispatch_mouse_click())
            elif self.mouse_down:
                self.gfx.dispatch_mouse_drag()

        if not page.allows_robot_control:
            if abs(self.rx) > 0.35 and dx == 0:
                dx = 1 if self.rx > 0 else -1

        if page.handle_input(self, dt, dpad_ready, dx, dy):
            self.last_dpad_time = now

    # -------------------------------------------------------------------------
    # Shared Chrome (Header, Beating Heart, Robot ID, Tabs, Footer)
    # -------------------------------------------------------------------------
    def draw_header_and_tabs(self):
        gfx = self.gfx
        gfx.fill_rect(0, 0, SCREEN_W, 30, 18, 22, 34)
        gfx.render_text("ASKALBOT CONTROLLER", 12, 15, gfx.font_title, 0, 229, 255, align="left_mid")

        bound_bots = self.robot.get_bound_robots()
        bound_n = len(bound_bots)
        with self.robot.lock:
            conn = self.robot.connected
            reconn = self.robot.reconnecting
            armed = self.robot.armed
            target = self.robot.control_target
            rid = self.robot.robot_id or "----"
            rtt = self.robot.rtt_ms
            fleet_n = len(self.robot.discovered_robots)

        is_swarm = (target == "ALL" and bound_n > 0)

        if reconn:
            badge_col = (255, 171, 0)
            heart_col = (255, 171, 0)
            badge_txt = "SCANNING FLEET..."
            scale = 1.0 + 0.15 * abs(math.sin(time.time() * 5.0))
        elif bound_n > 0:
            if is_swarm:
                armed_n = sum(1 for b in bound_bots if b["armed"])
                badge_col = (245, 150, 255) if armed_n > 0 else (255, 171, 0)
                badge_txt = f"ALL ({bound_n}) | {armed_n} ARMED"
            else:
                badge_col = (0, 230, 118) if armed else (255, 171, 0)
                arm_tag = "ARMED" if armed else "DISARM"
                badge_txt = f"[{rid}] {arm_tag} ({bound_n}B) {rtt}ms"
            heart_col = (217, 70, 239) if is_swarm else (255, 46, 99)
            phase = (time.time() * 1.35) % 1.0
            if phase < 0.13:
                scale = 1.0 + 0.36 * math.sin((phase / 0.13) * math.pi)
            elif 0.17 <= phase < 0.30:
                scale = 1.0 + 0.22 * math.sin(((phase - 0.17) / 0.13) * math.pi)
            else:
                scale = 1.0
        else:
            badge_col = (255, 171, 0)
            heart_col = (85, 95, 118)
            badge_txt = f"UNBOUND ({fleet_n} robot{'s' if fleet_n != 1 else ''} found)"
            scale = 0.92

        h_cx, h_cy = 232, 15
        base_size = 7.0 * scale
        if bound_n > 0 and scale > 1.06:
            gfx.draw_heart(h_cx, h_cy, base_size + 2.5, 255, 80, 130, 90)
        gfx.draw_heart(h_cx, h_cy, base_size, heart_col[0], heart_col[1], heart_col[2], 255)
        if bound_n == 0 and not reconn:
            gfx.draw_line(h_cx - 7, h_cy - 6, h_cx + 7, h_cy + 6, 255, 82, 82)

        gfx.render_text(badge_txt, 248, 15, gfx.font_small, badge_col[0], badge_col[1], badge_col[2], align="left_mid")

        # Top-right: [F+START] Quit + Samsung-style RG35XX H Device Battery Pill
        self.battery.refresh()
        if self.battery.available:
            gfx.render_text("[F+START] Quit", SCREEN_W - 64, 15, gfx.font_small, 150, 165, 190, align="right_mid")
            gfx.draw_samsung_battery(SCREEN_W - 49, 6, self.battery.percent, self.battery.charging)
        else:
            gfx.render_text("[F+START] Quit", SCREEN_W - 10, 15, gfx.font_small, 150, 165, 190, align="right_mid")

        gfx.fill_rect(0, 31, SCREEN_W, 33, 14, 18, 28)
        num_tabs = len(self.pages)
        tab_w = (SCREEN_W - 16 - (num_tabs - 1) * 2) // num_tabs
        for idx, page in enumerate(self.pages):
            tx = 8 + idx * (tab_w + 2)
            gfx.draw_interactive_button(
                tx, 34, tab_w, 26, page.title,
                active=(self.current_page_idx == idx),
                active_bg=(0, 229, 255),
                active_fg=(10, 14, 22),
                idle_bg=(24, 30, 46),
                font=gfx.font_small,
                on_click=lambda p=idx: self.switch_page(p),
            )
        gfx.draw_line(0, 64, SCREEN_W, 64, 45, 58, 88)

    def draw_footer(self):
        gfx = self.gfx
        if time.time() < self.toast_until and self.toast_msg:
            gfx.fill_rect(14, 408, SCREEN_W - 28, 28, 0, 80, 105)
            gfx.draw_rect(14, 408, SCREEN_W - 28, 28, 0, 229, 255)
            gfx.render_text(self.toast_msg, SCREEN_W // 2, 422, gfx.font_label, 255, 255, 255, align="center_both")
        else:
            gfx.fill_rect(14, 408, SCREEN_W - 28, 28, 16, 20, 32)
            gfx.draw_rect(14, 408, SCREEN_W - 28, 28, 36, 45, 70)
            with self.robot.lock:
                s_msg = self.robot.status_msg
            gfx.render_text(f"STATUS: {s_msg}", 24, 422, gfx.font_small, 160, 178, 205, align="left_mid")

        gfx.fill_rect(0, 442, SCREEN_W, 38, 18, 22, 34)
        gfx.draw_line(0, 442, SCREEN_W, 442, 45, 58, 88)
        gfx.render_text(self.current_page.legend, SCREEN_W // 2, 461, gfx.font_small, 185, 200, 225, align="center_both")

    # -------------------------------------------------------------------------
    # Main Loop
    # -------------------------------------------------------------------------
    def run(self):
        last_t = time.time()
        while self.running:
            now = time.time()
            dt = max(0.005, min(0.1, now - last_t))
            last_t = now

            self.poll_inputs(dt)
            if not self.running:
                break

            self.gfx.clear_hotspots()
            self.gfx.fill_rect(0, 0, SCREEN_W, SCREEN_H, 12, 15, 24)

            self.draw_header_and_tabs()
            self.current_page.render(self, self.gfx)
            self.draw_footer()
            self.gfx.draw_virtual_mouse(self.mouse_down)

            self.gfx.present()
            time.sleep(0.016)

        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
        self.sound.close()
        self.gfx.close()


if __name__ == "__main__":
    app = AskalBotControllerApp()
    app.run()

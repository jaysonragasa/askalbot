"""Page 7: CONF — Grouped Sub-Tabs for GENERAL (Export/Import Profiles) | CONNECTION (AP/Wi-Fi)."""

import os
import json

from .base import BasePage
from ..constants import SCREEN_W
from ..wifi_manager import AP_SSID, AP_PASS, AP_IP

PROFILE_DIR = "/mnt/mmc/askal_profiles"
NUM_SLOTS = 4


class ConfPage(BasePage):
    title = "7. CONF"
    legend = "[L1/R1] Sub-Tab (GENERAL/CONNECTION)  |  [L-Stick+A] Click  |  [D-Pad] Select Slot  |  [X] E-STOP"

    def __init__(self):
        self.sub_idx = 0  # 0 = GENERAL, 1 = CONNECTION
        self.slot_idx = 0  # 0..3 profile slots
        self.include_calib = False
        self._slot_cache = [None] * NUM_SLOTS
        self._reload_slots()

    def _slot_path(self, idx):
        return os.path.join(PROFILE_DIR, f"profile_{idx + 1}.json")

    def _reload_slots(self):
        for i in range(NUM_SLOTS):
            p = self._slot_path(i)
            if os.path.isfile(p):
                try:
                    with open(p, "r") as f:
                        self._slot_cache[i] = json.load(f)
                except Exception:
                    self._slot_cache[i] = None
            else:
                self._slot_cache[i] = None

    def _export_to_slot(self, app):
        try:
            os.makedirs(PROFILE_DIR, exist_ok=True)
            prof = app.robot.export_profile_dict()
            with open(self._slot_path(self.slot_idx), "w") as f:
                json.dump(prof, f, indent=2)
            self._slot_cache[self.slot_idx] = prof
            app.sound.play_bound()
            app.show_toast(f"Exported [{prof['robot_id']}] -> Slot {self.slot_idx + 1}!", 2.2)
        except Exception as exc:
            app.sound.play_error()
            app.show_toast(f"Export Failed: {exc}", 2.2)

    def _import_from_slot(self, app):
        prof = self._slot_cache[self.slot_idx]
        if not prof:
            app.sound.play_error()
            app.show_toast(f"Slot {self.slot_idx + 1} is empty — Export a robot first!")
            return

        app.show_toast(f"Importing Slot {self.slot_idx + 1} & Flashing NVS...", 2.0)

        def _done(ok, msg):
            if ok:
                app.sound.play_armed()
            else:
                app.sound.play_error()
            app.show_toast(msg, 2.5)

        app.robot.import_profile_async(prof, include_calib=self.include_calib, on_done=_done)

    def _delete_slot(self, app):
        p = self._slot_path(self.slot_idx)
        try:
            if os.path.isfile(p):
                os.remove(p)
            self._slot_cache[self.slot_idx] = None
            app.sound.play_unbound()
            app.show_toast(f"Cleared Profile Slot {self.slot_idx + 1}")
        except Exception as exc:
            app.sound.play_error()
            app.show_toast(f"Delete Failed: {exc}")

    def _switch_to_ap(self, app):
        app.show_toast("Signaling robots & starting Outdoor AP (ASKAL-CTRL)...", 2.8)

        def _done(ok, msg):
            app.sound.play_armed() if ok else app.sound.play_error()
            app.show_toast(msg, 2.8)

        app.wifi.switch_to_ap_async(app.robot, on_done=_done)

    def _switch_to_home(self, app):
        app.show_toast("Signaling robots & restoring Home Wi-Fi...", 2.8)

        def _done(ok, msg):
            app.sound.play_bound() if ok else app.sound.play_error()
            app.show_toast(msg, 2.8)

        app.wifi.switch_to_home_async(app.robot, on_done=_done)

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if app.just_pressed("L1") or app.just_pressed("R1"):
            self.sub_idx = 1 - self.sub_idx
            app.sound.play_tick(2 if self.sub_idx == 1 else 1)
            if self.sub_idx == 1:
                app.wifi.refresh_async(force=True)
            return False

        if self.sub_idx == 0 and dpad_ready and dy != 0:
            self.slot_idx = (self.slot_idx + dy) % NUM_SLOTS
            return True
        return False

    def render(self, app, gfx):
        # Sub-tab bar (y = 68..92): GENERAL | CONNECTION
        bar_x, bar_y, bar_w, bar_h = 14, 68, SCREEN_W - 28, 24
        tab_w = (bar_w - 6) // 2
        for i, title in enumerate(("GENERAL  (Export / Import Profiles)", "CONNECTION  (Home Wi-Fi / Outdoor AP)")):
            tx = bar_x + i * (tab_w + 6)
            gfx.draw_interactive_button(
                tx, bar_y, tab_w, bar_h, title,
                active=(self.sub_idx == i),
                active_bg=(0, 210, 245),
                active_fg=(10, 14, 22),
                idle_bg=(22, 28, 44),
                font=gfx.font_small,
                on_click=lambda idx=i: (
                    setattr(self, "sub_idx", idx),
                    app.wifi.refresh_async(force=True) if idx == 1 else self._reload_slots(),
                ),
            )

        if self.sub_idx == 0:
            self._render_general(app, gfx, top_y=98)
        else:
            self._render_connection(app, gfx, top_y=98)

    # -------------------------------------------------------------------------
    # Sub-Tab 1: GENERAL (Robot Parameter Profile Export / Import to Flash)
    # -------------------------------------------------------------------------
    def _render_general(self, app, gfx, top_y=98):
        # Left Column: 4 Saved Robot Profile Slots
        lx, lw = 14, 300
        gfx.render_text("SAVED ROBOT PROFILES (/mnt/mmc/askal_profiles)", lx, top_y + 8, gfx.font_small, 165, 185, 215, align="left_mid")

        for i in range(NUM_SLOTS):
            ry = top_y + 22 + i * 68
            rh = 62
            sel = (self.slot_idx == i)
            prof = self._slot_cache[i]

            bg = (28, 38, 62) if sel else (18, 23, 36)
            bd = (255, 214, 0) if sel else (46, 58, 88)
            gfx.fill_rect(lx, ry, lw, rh, bg[0], bg[1], bg[2])
            gfx.draw_rect(lx, ry, lw, rh, bd[0], bd[1], bd[2], thickness=(2 if sel else 1))

            if prof:
                rname = prof.get("robot_name", "ASKAL")
                saved_at = prof.get("saved_at", "")
                lnk = prof.get("linkage", {})
                pose = prof.get("pose", {})
                gfx.render_text(
                    f"SLOT {i + 1}:  {rname}",
                    lx + 10, ry + 15, gfx.font_btn, 0, 229, 255, align="left_mid",
                )
                gfx.render_text(
                    saved_at,
                    lx + lw - 10, ry + 15, gfx.font_small, 145, 165, 198, align="right_mid",
                )
                gfx.render_text(
                    f"Body:{lnk.get('bodyL', 0):.0f}x{lnk.get('bodyW', 0):.0f}  Fem:{lnk.get('femur', 0):.0f}  Tib:{lnk.get('tibia', 0):.0f}",
                    lx + 10, ry + 35, gfx.font_small, 210, 224, 244, align="left_mid",
                )
                gfx.render_text(
                    f"Pose: X{pose.get('initX', 0):+.1f} Y{pose.get('initY', 0):.1f} Z{pose.get('initZ', 0):.1f}  Spd:{pose.get('servoSpeed', 0):.0f}",
                    lx + 10, ry + 51, gfx.font_small, 140, 225, 175, align="left_mid",
                )
            else:
                gfx.render_text(
                    f"SLOT {i + 1}:  [ EMPTY PROFILE ]",
                    lx + 10, ry + rh // 2, gfx.font_label, 120, 138, 168, align="left_mid",
                )

            gfx.register_hotspot(lx, ry, lw, rh, on_click=lambda idx=i: setattr(self, "slot_idx", idx))

        # Right Column: Active Robot Snapshot + Export / Import Controls
        rx = 322
        rw = SCREEN_W - 14 - rx

        with app.robot.lock:
            rid = app.robot.robot_id or "NONE"
            rname = app.robot.robot_name or "Disconnected"
            conn = app.robot.connected
            lnk = dict(app.robot.linkage)
            ix, iy, iz = app.robot.init_x, app.robot.init_y, app.robot.init_z
            spd, sw_spd = app.robot.servo_speed, app.robot.swing_speed

        # Active Robot Summary Card
        gfx.fill_rect(rx, top_y + 22, rw, 94, 16, 22, 34)
        gfx.draw_rect(rx, top_y + 22, rw, 94, 48, 66, 102)
        st_col = (0, 230, 118) if conn else (255, 171, 0)
        gfx.render_text(
            f"ACTIVE ROBOT: {rname} [{rid}]",
            rx + 10, top_y + 38, gfx.font_label, st_col[0], st_col[1], st_col[2], align="left_mid",
        )
        gfx.render_text(
            f"Chassis: L {lnk.get('bodyL', 0):.1f}mm  x  W {lnk.get('bodyW', 0):.1f}mm",
            rx + 10, top_y + 58, gfx.font_small, 210, 224, 245, align="left_mid",
        )
        gfx.render_text(
            f"4-Bar: F{lnk.get('femur', 0):.1f} T{lnk.get('tibia', 0):.1f} C{lnk.get('coxa', 0):.1f} R{lnk.get('rod', 0):.1f}",
            rx + 10, top_y + 76, gfx.font_small, 180, 200, 230, align="left_mid",
        )
        gfx.render_text(
            f"Pose: X{ix:+.1f} Y{iy:.1f} Z{iz:.1f} | Spd:{spd:.0f}/{sw_spd:.0f}",
            rx + 10, top_y + 96, gfx.font_small, 0, 229, 255, align="left_mid",
        )

        # Toggle: Include Servo Calib (OFF recommended for brand-new robot builds!)
        gfx.draw_interactive_button(
            rx, top_y + 124, rw, 34,
            f"INCLUDE SERVO CALIB ON IMPORT: {'ON' if self.include_calib else 'OFF (New Bot)'}",
            active=self.include_calib,
            active_bg=(255, 171, 0),
            active_fg=(14, 18, 28),
            idle_bg=(26, 34, 54),
            font=gfx.font_small,
            on_click=lambda: setattr(self, "include_calib", not self.include_calib),
        )

        # EXPORT Button
        gfx.draw_interactive_button(
            rx, top_y + 166, rw, 44,
            f"EXPORT ROBOT PARAMS  ->  SLOT {self.slot_idx + 1}",
            active=True,
            active_bg=(0, 185, 225),
            active_fg=(10, 14, 22),
            font=gfx.font_label,
            on_click=lambda: self._export_to_slot(app),
        )

        # IMPORT & SAVE TO FLASH Button
        has_data = self._slot_cache[self.slot_idx] is not None
        gfx.draw_interactive_button(
            rx, top_y + 218, rw, 46,
            f"IMPORT SLOT {self.slot_idx + 1}  &  SAVE TO FLASH",
            active=has_data,
            active_bg=(0, 220, 115),
            active_fg=(10, 16, 24),
            idle_bg=(26, 34, 52),
            font=gfx.font_label,
            on_click=lambda: self._import_from_slot(app),
        )

        # DELETE SLOT Button
        gfx.draw_interactive_button(
            rx, top_y + 272, rw, 30,
            f"CLEAR PROFILE SLOT {self.slot_idx + 1}",
            active=False,
            idle_bg=(56, 26, 32),
            font=gfx.font_small,
            on_click=lambda: self._delete_slot(app),
        )

    # -------------------------------------------------------------------------
    # Sub-Tab 2: CONNECTION (Anbernic Home Wi-Fi STA <-> Outdoor AP ASKAL-CTRL)
    # -------------------------------------------------------------------------
    def _render_connection(self, app, gfx, top_y=98):
        app.wifi.refresh_async()
        with app.wifi.lock:
            w_mode = app.wifi.mode
            w_ssid = app.wifi.ssid
            w_ip = app.wifi.ip
            w_busy = app.wifi.busy
            w_status = app.wifi.status_text

        bound_n = len(app.robot.get_bound_robots())

        # 1. Live Network Status Card
        bx, bw = 14, SCREEN_W - 28
        gfx.fill_rect(bx, top_y, bw, 66, 16, 22, 34)
        st_bd = (255, 171, 0) if w_mode == "AP" else (0, 230, 118)
        gfx.draw_rect(bx, top_y, bw, 66, st_bd[0], st_bd[1], st_bd[2], thickness=2)

        badge_txt = "OUTDOOR AP MODE" if w_mode == "AP" else "HOME WIFI (STA)"
        gfx.render_text(
            f"ANBERNIC NETWORK:  {badge_txt}",
            bx + 14, top_y + 18, gfx.font_btn, st_bd[0], st_bd[1], st_bd[2], align="left_mid",
        )
        gfx.render_text(
            f"BOUND ONLINE: {bound_n}",
            bx + bw - 14, top_y + 18, gfx.font_label, 0, 229, 255, align="right_mid",
        )
        sub_info = "Switching..." if w_busy else ("SSH & OTA Ready" if w_mode == "STA" else "DHCP: 192.168.50.10-50")
        gfx.render_text(
            f"SSID: {w_ssid}   |   IP: {w_ip}   |   {sub_info}",
            bx + 14, top_y + 46, gfx.font_mono, 210, 224, 246, align="left_mid",
        )

        # 2. Big Two-Column Mode Selector Cards
        cy = top_y + 76
        ch = 114
        cw = (bw - 12) // 2

        # Left Card: HOME WIFI (STA)
        is_sta = (w_mode == "STA")
        gfx.draw_interactive_button(
            bx, cy, cw, ch, "",
            active=is_sta,
            active_bg=(16, 74, 58),
            idle_bg=(22, 28, 44),
            on_click=lambda: self._switch_to_home(app),
        )
        gfx.render_text(
            "CONNECT TO HOME WIFI (STA)",
            bx + cw // 2, cy + 24, gfx.font_btn, (0, 230, 118)[0] if is_sta else 210, (0, 230, 118)[1] if is_sta else 222, (0, 230, 118)[2] if is_sta else 240, align="center_both",
        )
        gfx.render_text("Normal router / hotspot mode", bx + cw // 2, cy + 50, gfx.font_small, 195, 215, 238, align="center_both")
        gfx.render_text("Full SSH + ESP32 OTA + Internet", bx + cw // 2, cy + 70, gfx.font_small, 155, 210, 185, align="center_both")
        gfx.render_text(
            "[ ACTIVE ]" if is_sta else "Click -> Tells robots to rejoin Home Wi-Fi",
            bx + cw // 2, cy + 94, gfx.font_small, 255, 214, 0, align="center_both",
        )

        # Right Card: OUTDOOR AP (ASKAL-CTRL)
        is_ap = (w_mode == "AP")
        rx = bx + cw + 12
        gfx.draw_interactive_button(
            rx, cy, cw, ch, "",
            active=is_ap,
            active_bg=(110, 62, 16),
            idle_bg=(22, 28, 44),
            on_click=lambda: self._switch_to_ap(app),
        )
        gfx.render_text(
            f"ANBERNIC AS AP ({AP_SSID})",
            rx + cw // 2, cy + 24, gfx.font_btn, (255, 214, 0)[0] if is_ap else 210, (255, 214, 0)[1] if is_ap else 222, (255, 214, 0)[2] if is_ap else 240, align="center_both",
        )
        gfx.render_text(f"Broadcasts {AP_SSID} @ {AP_IP}", rx + cw // 2, cy + 50, gfx.font_small, 195, 215, 238, align="center_both")
        gfx.render_text(f"Pass: {AP_PASS}  |  Outdoor Swarm Ready!", rx + cw // 2, cy + 70, gfx.font_small, 255, 200, 140, align="center_both")
        gfx.render_text(
            "[ ACTIVE ]" if is_ap else "Click -> Tells robots to join ASKAL-CTRL",
            rx + cw // 2, cy + 94, gfx.font_small, 255, 214, 0, align="center_both",
        )

        # 3. Manual Robot Handoff & Fleet Probe Buttons
        hy = cy + ch + 10
        hw = (bw - 16) // 3
        gfx.draw_interactive_button(
            bx, hy, hw, 36, "TELL BOTS: JOIN AP",
            idle_bg=(48, 34, 66), font=gfx.font_small,
            on_click=lambda: (app.robot.send_wifi_handoff("ap"), app.sound.play_tick(2), app.show_toast("Sent Wi-Fi Handoff: JOIN ASKAL-CTRL")),
        )
        gfx.draw_interactive_button(
            bx + hw + 8, hy, hw, 36, "TELL BOTS: JOIN HOME",
            idle_bg=(24, 48, 66), font=gfx.font_small,
            on_click=lambda: (app.robot.send_wifi_handoff("home"), app.sound.play_tick(1), app.show_toast("Sent Wi-Fi Handoff: JOIN HOME WIFI")),
        )
        gfx.draw_interactive_button(
            bx + (hw + 8) * 2, hy, bw - (hw + 8) * 2, 36, "RESCAN ROBOTS",
            active=True, active_bg=(0, 185, 225), font=gfx.font_small,
            on_click=lambda: (app.robot.send_discovery_probe(), app.wifi.refresh_async(force=True), app.sound.play_tick(2), app.show_toast("Broadcasting Fleet Discovery Probe...")),
        )

        # 4. Safety Footer Note
        ny = hy + 44
        gfx.fill_rect(bx, ny, bw, 400 - ny, 14, 18, 30)
        gfx.draw_rect(bx, ny, bw, 400 - ny, 38, 50, 78)
        note = "BUSY: Switching network..." if w_busy else (
            "Auto-Handoff: Robots receive switch cmd before AP toggles. Exiting [F+START] restores Home Wi-Fi!"
        )
        gfx.render_text(note, bx + bw // 2, ny + (400 - ny) // 2, gfx.font_small, 165, 192, 225, align="center_both")

"""Page 1: MAIN HUD — Multi-Bot Target Toggle, DJI CSC Arm/Disarm & Live Locomotion."""

import math
import time

from .base import BasePage
from ..constants import BODY_WIDTH, SCREEN_W


class MainPage(BasePage):
    title = "1. MAIN"
    allows_robot_control = True
    legend = "[SELECT] Tabs  |  [A] Auto-Balance  |  [Y] R-Stick  |  [B] L-Stick  |  [R3] Ht=0  |  [X] E-STOP"

    CSC_HOLD_SEC = 1.5
    HEIGHT_MAX_STRETCH_MM = 28.0   # +28 mm taller (sent as sz = -28 mm)
    HEIGHT_MAX_CROUCH_MM = -35.0   # -35 mm lower  (sent as sz = +35 mm)
    HEIGHT_RATE_MM_S = 42.0        # Smooth adjustable stretch/bend rate
    HEIGHT_DEADZONE = 0.22         # Prevents thumb Y-drift while strafing left/right

    def __init__(self):
        self.left_x_mode = "TURN"          # "TURN" (Car Ackermann radius) or "STRAFE" (Crab walk)
        self.right_stick_mode = "ATTITUDE" # "ATTITUDE" (Pitch & Roll) or "HEIGHT_STRAFE" (Height & Strafe)
        self.height_offset_mm = 0.0        # +mm = Stretch taller, -mm = Bend/crouch lower
        self.focus_idx = 0                 # 0: L-Stick, 1: R-Stick, 2: March, 3: Active Bot / ALL
        self.csc_hold_time = 0.0
        self.csc_last_tick = -1
        self.csc_triggered = False

    def on_leave(self, app):
        # Reset temporary height offset safely on E-Stop or tab switch
        self.height_offset_mm = 0.0

    def _toggle_left_mode(self, app):
        self.left_x_mode = "STRAFE" if self.left_x_mode == "TURN" else "TURN"
        app.sound.play_tick(2 if self.left_x_mode == "STRAFE" else 1)
        app.show_toast(f"Left Stick X-Axis: {self.left_x_mode} Mode")

    def _toggle_right_mode(self, app):
        if self.right_stick_mode == "ATTITUDE":
            self.right_stick_mode = "HEIGHT_STRAFE"
            app.sound.play_tick(2)
            app.show_toast("Right Stick: HEIGHT (Up/Dn) + STRAFE (L/R) — Click R3 to Reset Height")
        else:
            self.right_stick_mode = "ATTITUDE"
            app.sound.play_tick(1)
            app.show_toast("Right Stick: PITCH & ROLL Attitude Mode")

    def _reset_height(self, app):
        self.height_offset_mm = 0.0
        app.sound.play_tick(1)
        app.show_toast("Leg Height Reset to Original (0 mm)")

    def _activate_toolbar_item(self, app, idx):
        if idx == 0:
            self._toggle_left_mode(app)
        elif idx == 1:
            self._toggle_right_mode(app)
        elif idx == 2:
            if not app.robot.armed:
                app.sound.play_error()
                app.show_toast("Robot DISARMED — Hold Both Sticks Down-In (1.5s) to ARM")
                return
            app.march_in_place = not app.march_in_place
            state = "ENABLED" if app.march_in_place else "DISABLED"
            app.show_toast(f"March in Place: {state}")
        elif idx == 3:
            # Cycle exclusively through bound robots + ALL (Swarm Sync)
            ok, msg = app.robot.cycle_control_target(direction=1)
            if ok:
                app.sound.play_tick(2)
                app.show_toast(msg)
            else:
                app.sound.play_error()
                app.show_toast(msg)
                app.switch_page(1)  # Jump straight to 2. BIND if none bound yet

    def _is_csc_held(self, app):
        down_in = (app.lx > 0.62 and app.ly > 0.62 and app.rx < -0.62 and app.ry > 0.62)
        down_out = (app.lx < -0.62 and app.ly > 0.62 and app.rx > 0.62 and app.ry > 0.62)
        return down_in or down_out

    def _trigger_arm_toggle(self, app, cur_armed, target_label):
        want_arm = not cur_armed
        app.march_in_place = False
        self.height_offset_mm = 0.0

        def on_done(ok, armed_now, mode_now):
            if ok:
                if want_arm:
                    app.sound.play_armed()
                    app.show_toast(f"ARMED {target_label} — In SLEEP Pose (Press R2 to STAND)", duration=2.6)
                else:
                    app.sound.play_disarmed()
                    app.show_toast(f"DISARMING {target_label} — Folding to SLEEP -> PWM OFF", duration=2.6)
            else:
                app.sound.play_error()
                app.show_toast(str(mode_now))

        app.robot.set_armed_async(want_arm, force=False, on_done=on_done)

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        bound_bots = app.robot.get_bound_robots()
        bound_count = len(bound_bots)
        with app.robot.lock:
            is_armed = app.robot.armed
            target = app.robot.control_target
            rid = app.robot.robot_id or "----"

        target_label = f"ALL ({bound_count} BOTS)" if target == "ALL" else f"[{rid}]"

        # 1. DJI-Style Dual-Stick CSC Arming / Disarming (1.5s hold)
        if self._is_csc_held(app):
            app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)
            if bound_count == 0:
                if not self.csc_triggered:
                    self.csc_triggered = True
                    app.sound.play_error()
                    app.show_toast("No bound robots online — Open [2. BIND] tab!")
                return False

            if not self.csc_triggered:
                self.csc_hold_time += dt
                tick_stage = int((self.csc_hold_time / self.CSC_HOLD_SEC) * 3.0)
                if tick_stage > self.csc_last_tick and tick_stage < 3:
                    self.csc_last_tick = tick_stage
                    app.sound.play_tick(tick_stage)
                if self.csc_hold_time >= self.CSC_HOLD_SEC:
                    self.csc_triggered = True
                    self._trigger_arm_toggle(app, is_armed, target_label)
            return False
        else:
            self.csc_hold_time = 0.0
            self.csc_last_tick = -1
            self.csc_triggered = False

        # 2. Shoulder Mode Buttons: L1=TROT, L2=CREEP (4-Beat COG Shift), R2=STAND, R1=SLEEP
        for btn_name, mode_name, desc in (
            ("L1", "TROT", "TROT (2-Beat Diagonal)"),
            ("L2", "WALK", "CREEP (4-Beat COG Shift)"),
            ("R2", "STAND", "STAND Pose"),
            ("R1", "SLEEP", "SLEEP Pose"),
        ):
            if app.just_pressed(btn_name):
                if bound_count == 0:
                    app.sound.play_error()
                    app.show_toast("No bound robots — Press SELECT for [2. BIND]")
                elif not is_armed:
                    app.sound.play_error()
                    app.show_toast(f"{target_label} DISARMED — Hold Sticks Down-In (1.5s) to ARM")
                else:
                    if mode_name == "SLEEP":
                        app.march_in_place = False
                        self.height_offset_mm = 0.0
                    app.robot.set_mode_async(mode_name)
                    app.show_toast(f"{target_label} -> {desc}")

        # 3. D-Pad Navigation on Main Page Toolbar (4 items)
        if app.just_pressed("LEFT") or app.just_pressed("UP"):
            self.focus_idx = (self.focus_idx - 1) % 4
        elif app.just_pressed("RIGHT") or app.just_pressed("DOWN"):
            self.focus_idx = (self.focus_idx + 1) % 4

        if (app.just_pressed("START") and not app.buttons["F"]) or app.just_pressed("L3"):
            self._activate_toolbar_item(app, self.focus_idx)

        # Quick In-Drive Stick Toggles, R3 Height Reset & [A] MPU6050 Auto-Balance Toggle
        if app.just_pressed("A"):
            new_bal = app.robot.toggle_balance_fast()
            app.sound.play_tick(2 if new_bal else 1)
            with app.robot.lock:
                imu_ok = app.robot.imu.get("ok", False)
            if not imu_ok:
                app.show_toast(f"MPU6050 Auto-Balance: {'ON' if new_bal else 'OFF'} (No IMU detected)")
            else:
                app.show_toast(f"MPU6050 Auto-Balance: {'ON (Self-Level + Push React)' if new_bal else 'OFF'}")
        if app.just_pressed("Y"):
            self._toggle_right_mode(app)
        if app.just_pressed("B"):
            self._toggle_left_mode(app)
        if app.just_pressed("R3"):
            self._reset_height(app)

        # 4. Compute Robot Locomotion, Attitude & Adjustable Height (only when armed)
        if not is_armed or bound_count == 0:
            app.march_in_place = False
            self.height_offset_mm = 0.0
            app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)
            return False

        fwd = -app.ly
        if self.left_x_mode == "TURN":
            turn = app.lx
            l_strafe = 0.0
        else:
            turn = 0.0
            l_strafe = app.lx

        if self.right_stick_mode == "ATTITUDE":
            pitch = -app.ry
            roll = app.rx
            r_strafe = 0.0
        else:
            pitch = 0.0
            roll = 0.0
            r_strafe = app.rx
            # Hold-and-latch height offset: Push Up -> stretch (+mm), Push Down -> bend/crouch (-mm)
            up_cmd = -app.ry
            if abs(up_cmd) > self.HEIGHT_DEADZONE:
                scaled = (abs(up_cmd) - self.HEIGHT_DEADZONE) / (1.0 - self.HEIGHT_DEADZONE)
                signed_cmd = scaled if up_cmd > 0 else -scaled
                self.height_offset_mm = max(
                    self.HEIGHT_MAX_CROUCH_MM,
                    min(self.HEIGHT_MAX_STRETCH_MM, self.height_offset_mm + signed_cmd * self.HEIGHT_RATE_MM_S * dt),
                )

        strafe = max(-1.0, min(1.0, l_strafe + r_strafe))
        # Firmware fzW = initZ + sz (initZ is negative, so -height_offset_mm stretches legs taller!)
        sz_cmd = -self.height_offset_mm
        app.robot.set_control(fwd, turn, strafe, pitch, roll, app.march_in_place, sz=sz_cmd)
        return False

    def render(self, app, gfx):
        bound_bots = app.robot.get_bound_robots()
        bound_count = len(bound_bots)
        with app.robot.lock:
            cur_mode = app.robot.mode
            cur_armed = app.robot.armed
            cur_disarming = app.robot.disarming
            target = app.robot.control_target
            rid = app.robot.robot_id or "----"
            ix, iy, iz = app.robot.init_x, app.robot.init_y, app.robot.init_z
            spd = app.robot.servo_speed
            body_w = float(app.robot.linkage.get("bodyW", BODY_WIDTH))
            imu = dict(app.robot.imu)

        is_swarm = (target == "ALL" and bound_count > 0)
        target_label = f"ALL ({bound_count} BOTS)" if is_swarm else f"[{rid}]"
        is_ht_mode = (self.right_stick_mode == "HEIGHT_STRAFE")

        # 1. Shoulder Mode Row: L1=TROT, L2=WALK | R2=STAND, R1=SLEEP
        sy = 70
        gfx.draw_interactive_button(
            14, sy, 136, 32, "L1: TROT", active=(cur_armed and cur_mode == "TROT"), active_bg=(0, 229, 255)
        )
        gfx.draw_interactive_button(
            158, sy, 136, 32, "L2: CREEP", active=(cur_armed and cur_mode == "WALK"), active_bg=(41, 182, 246)
        )
        gfx.draw_interactive_button(
            346, sy, 136, 32, "R2: STAND", active=(cur_armed and cur_mode == "STAND"), active_bg=(0, 230, 118)
        )
        gfx.draw_interactive_button(
            490, sy, 136, 32, "R1: SLEEP", active=(cur_armed and cur_mode == "SLEEP"),
            active_bg=(171, 71, 188), active_fg=(255, 255, 255),
        )

        # 2. D-Pad Navigable 4-Item Toolbar Row (y=110..144)
        ty = 110
        l_lbl = f"[B] L: {self.left_x_mode}"
        l_col = (0, 229, 255) if self.left_x_mode == "TURN" else (255, 171, 0)
        gfx.draw_interactive_button(
            14, ty, 146, 34, l_lbl, active=True, focused=(self.focus_idx == 0),
            active_bg=l_col, font=gfx.font_small,
        )

        r_lbl = "[Y] R: HT/STRAFE" if is_ht_mode else "[Y] R: PITCH/ROLL"
        r_col = (255, 171, 0) if is_ht_mode else (0, 230, 118)
        gfx.draw_interactive_button(
            166, ty, 162, 34, r_lbl, active=True, focused=(self.focus_idx == 1),
            active_bg=r_col, font=gfx.font_small,
        )

        march_label = f"MARCH: {'ON' if app.march_in_place else 'OFF'}"
        gfx.draw_interactive_button(
            334, ty, 116, 34, march_label, active=app.march_in_place, focused=(self.focus_idx == 2),
            active_bg=(0, 230, 118), font=gfx.font_small,
        )

        # Target Toggle Button (Cycles ONLY through your bound robots + ALL SWARM!)
        if bound_count == 0:
            tgt_btn_lbl = "NO BOT [2.BIND]"
            tgt_col = (255, 171, 0)
            tgt_fg = (10, 14, 22)
        elif is_swarm:
            tgt_btn_lbl = f"TARGET: ALL ({bound_count})"
            tgt_col = (217, 70, 239)
            tgt_fg = (255, 255, 255)
        else:
            pos_idx = next((i + 1 for i, b in enumerate(bound_bots) if b["id"] == rid), 1)
            tgt_btn_lbl = f"BOT: [{rid}] {pos_idx}/{bound_count}"
            tgt_col = (0, 229, 255)
            tgt_fg = (10, 14, 22)

        gfx.draw_interactive_button(
            456, ty, 170, 34, tgt_btn_lbl, active=True, focused=(self.focus_idx == 3),
            active_bg=tgt_col, active_fg=tgt_fg, font=gfx.font_small,
        )

        # 3. Left Stick Panel (x=14..214)
        gfx.fill_rect(14, 154, 200, 248, 18, 22, 34)
        gfx.draw_rect(14, 154, 200, 248, 42, 54, 82)
        l_title = "LEFT STICK (FWD + TURN)" if self.left_x_mode == "TURN" else "LEFT STICK (FWD + STRAFE)"
        gfx.render_text(l_title, 114, 164, gfx.font_small, 0, 229, 255, align="center")
        gfx.draw_radar_gauge(114, 246, 56, app.lx, app.ly, (0, 229, 255) if self.left_x_mode == "TURN" else (255, 171, 0))

        fwd_val = -app.ly
        x_val = app.lx
        if self.left_x_mode == "TURN":
            gfx.render_text(f"FWD : {fwd_val:+.2f}   TURN: {x_val:+.2f}", 114, 316, gfx.font_mono, 210, 225, 245, align="center")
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
                r_mm = (body_w * 0.5) * ((2.0 - abs_u) / abs_u)
                dir_str = "R" if x_val > 0 else "L"
                r_text = f"Turn Radius R: {r_mm:.0f} mm ({dir_str})"
                if x_val > 0:
                    s_l = fwd_val * 100.0
                    s_r = fwd_val * (1.0 - abs_u) * 100.0
                else:
                    s_l = fwd_val * (1.0 - abs_u) * 100.0
                    s_r = fwd_val * 100.0
            gfx.render_text(r_text, 114, 340, gfx.font_small, 0, 229, 255, align="center")
            gfx.render_text(f"Stride L:{s_l:+4.0f}%  R:{s_r:+4.0f}%", 114, 360, gfx.font_mono, 150, 175, 205, align="center")
        else:
            gfx.render_text(f"FWD : {fwd_val:+.2f}   STRF: {x_val:+.2f}", 114, 316, gfx.font_mono, 210, 225, 245, align="center")
            gfx.render_text("Mode: Lateral Crab Strafe", 114, 340, gfx.font_small, 255, 171, 0, align="center")
            gfx.render_text(f"Coxa Lat: {x_val * 100.0:+4.0f}%", 114, 360, gfx.font_mono, 150, 175, 205, align="center")

        # Center Robot Status, Arming State & E-Stop Panel (x=222..418)
        gfx.fill_rect(222, 154, 196, 248, 18, 22, 34)
        border_c = (217, 70, 239) if is_swarm else (42, 54, 82)
        gfx.draw_rect(222, 154, 196, 248, border_c[0], border_c[1], border_c[2], thickness=(2 if is_swarm else 1))

        # Arming / Target Pill at Top of Center Panel
        if bound_count == 0:
            gfx.fill_rect(230, 160, 180, 22, 70, 32, 18)
            gfx.draw_rect(230, 160, 180, 22, 255, 171, 0)
            gfx.render_text("UNBOUND -> [2. BIND]", 320, 171, gfx.font_small, 255, 214, 0, align="center_both")
        elif cur_disarming:
            gfx.fill_rect(230, 160, 180, 22, 72, 48, 14)
            gfx.draw_rect(230, 160, 180, 22, 255, 171, 0)
            gfx.render_text(f"FOLDING {target_label}...", 320, 171, gfx.font_small, 255, 214, 0, align="center_both")
        elif not cur_armed:
            gfx.fill_rect(230, 160, 180, 22, 68, 22, 28)
            gfx.draw_rect(230, 160, 180, 22, 255, 82, 82)
            gfx.render_text(f"DISARMED {target_label}", 320, 171, gfx.font_small, 255, 120, 120, align="center_both")
        elif is_swarm:
            armed_n = sum(1 for b in bound_bots if b["armed"])
            gfx.fill_rect(230, 160, 180, 22, 62, 18, 72)
            gfx.draw_rect(230, 160, 180, 22, 217, 70, 239)
            gfx.render_text(f"SWARM {armed_n}/{bound_count} | {cur_mode}", 320, 171, gfx.font_small, 245, 160, 255, align="center_both")
        else:
            gfx.fill_rect(230, 160, 180, 22, 14, 58, 36)
            gfx.draw_rect(230, 160, 180, 22, 0, 230, 118)
            gfx.render_text(f"ARMED [{rid}] | {cur_mode}", 320, 171, gfx.font_small, 0, 230, 118, align="center_both")

        # Artificial Horizon / Pitch, Roll, Live IMU & Height Indicator
        h_cx, h_cy, h_r = 320, 224, 32
        gfx.fill_circle(h_cx, h_cy, h_r, 12, 16, 26)
        imu_ok = bool(imu.get("ok", False))
        imu_bal = bool(imu.get("bal", False))
        imu_pushed = bool(imu.get("pushed", False))
        ring_col = (255, 82, 82) if imu_pushed else ((0, 229, 255) if (imu_ok and imu_bal) else (58, 72, 108))
        gfx.draw_circle(h_cx, h_cy, h_r, ring_col[0], ring_col[1], ring_col[2], thickness=2)

        # Draw subtle live MPU6050 chassis attitude line when IMU is connected
        if imu_ok:
            im_p = float(imu.get("pitch", 0.0))
            im_r = float(imu.get("roll", 0.0))
            im_rad = math.radians(max(-45.0, min(45.0, im_r)))
            im_off = int(max(-18, min(18, (im_p / 25.0) * 18.0)))
            ix1 = h_cx - int(math.cos(im_rad) * 26)
            iy1 = h_cy + im_off - int(math.sin(im_rad) * 26)
            ix2 = h_cx + int(math.cos(im_rad) * 26)
            iy2 = h_cy + im_off + int(math.sin(im_rad) * 26)
            im_col = (255, 82, 82) if imu_pushed else (0, 229, 255)
            gfx.draw_line(ix1, iy1, ix2, iy2, im_col[0], im_col[1], im_col[2])

        pitch_deg = 0.0 if is_ht_mode else (-app.ry * 15.0)
        roll_deg = 0.0 if is_ht_mode else (app.rx * 15.0)
        roll_rad = math.radians(roll_deg)
        if is_ht_mode:
            vert_offset = int(-self.height_offset_mm / 35.0 * 18.0)
            bar_col = (255, 196, 0)
        else:
            vert_offset = int((-app.ry) * 16)
            bar_col = (0, 230, 118)
        lx1 = h_cx - int(math.cos(roll_rad) * 20)
        ly1 = h_cy + vert_offset - int(math.sin(roll_rad) * 20)
        lx2 = h_cx + int(math.cos(roll_rad) * 20)
        ly2 = h_cy + vert_offset + int(math.sin(roll_rad) * 20)
        gfx.draw_line(lx1, ly1, lx2, ly2, bar_col[0], bar_col[1], bar_col[2])
        gfx.fill_circle(h_cx, h_cy + vert_offset, 4, 0, 229, 255)

        if bound_count > 0 and not cur_armed:
            gfx.render_text("Hold Sticks Down-In", 320, 264, gfx.font_small, 255, 214, 0, align="center")
            gfx.render_text(f"1.5s to ARM {target_label}", 320, 280, gfx.font_small, 255, 171, 0, align="center")
        elif cur_armed and cur_mode == "SLEEP":
            gfx.render_text("Energized in SLEEP", 320, 264, gfx.font_small, 0, 229, 255, align="center")
            gfx.render_text("Press R2: STAND", 320, 280, gfx.font_small, 0, 230, 118, align="center")
        else:
            eff_z = max(-135.0, min(-45.0, iz - self.height_offset_mm))
            gfx.render_text(f"Pose X:{ix:.0f} Y:{iy:.0f} Z:{eff_z:.0f}", 320, 264, gfx.font_mono, 185, 200, 225, align="center")
            if imu_pushed:
                gfx.render_text("PUSH DETECTED! BRACING", 320, 282, gfx.font_small, 255, 100, 100, align="center")
            elif abs(self.height_offset_mm) > 0.3:
                gfx.render_text(f"Height Shift: {self.height_offset_mm:+.1f} mm", 320, 282, gfx.font_mono, 255, 196, 0, align="center")
            elif imu_ok and imu_bal:
                gfx.render_text(f"BAL ON | P:{imu['pitch']:+.1f} R:{imu['roll']:+.1f}", 320, 282, gfx.font_mono, 0, 230, 118, align="center")
            else:
                gfx.render_text(f"Servo Speed: {spd:.0f} deg/s", 320, 282, gfx.font_mono, 0, 229, 255, align="center")

        # [X] Emergency Stop Box
        estop_active = (time.time() < app.estop_flash_until) or app.buttons["X"]
        gfx.draw_interactive_button(
            234, 306, 172, 34, "[X] E-STOP (ALL)",
            active=estop_active, active_bg=(255, 50, 50), active_fg=(255, 255, 255),
            idle_bg=(65, 22, 28), font=gfx.font_label,
        )

        # Quick Hotkey Status Pills (A: Balance, B: L-Mode, Y: R-Mode, R3: Reset Height)
        gfx.draw_interactive_button(
            228, 352, 43, 28, "A:BAL",
            active=(imu_bal or app.buttons["A"]),
            active_bg=(0, 230, 118), idle_bg=(28, 34, 52), font=gfx.font_small,
        )
        gfx.draw_interactive_button(
            275, 352, 43, 28, "B:L",
            active=(self.left_x_mode == "STRAFE" or app.buttons["B"]),
            active_bg=(255, 171, 0), idle_bg=(28, 34, 52), font=gfx.font_small,
        )
        gfx.draw_interactive_button(
            322, 352, 43, 28, "Y:R",
            active=(is_ht_mode or app.buttons["Y"]),
            active_bg=(255, 171, 0), idle_bg=(28, 34, 52), font=gfx.font_small,
        )
        gfx.draw_interactive_button(
            369, 352, 43, 28, "R3:0",
            active=(abs(self.height_offset_mm) > 0.3 or app.buttons["R3"]),
            active_bg=(0, 229, 255), idle_bg=(28, 34, 52), font=gfx.font_small,
        )

        # Right Stick Panel (x=426..626)
        gfx.fill_rect(426, 154, 200, 248, 18, 22, 34)
        r_bcol = (255, 171, 0) if is_ht_mode else (42, 54, 82)
        gfx.draw_rect(426, 154, 200, 248, r_bcol[0], r_bcol[1], r_bcol[2], thickness=(2 if is_ht_mode else 1))

        if is_ht_mode:
            gfx.render_text("R-STICK (HT + STRAFE)", 526, 164, gfx.font_small, 255, 196, 0, align="center")
            gfx.draw_radar_gauge(514, 244, 54, app.rx, app.ry, (255, 171, 0))

            # Vertical Height Offset Bar Gauge on right side of panel (x=592..608, y=190..298)
            bx, by, bw, bh = 594, 190, 14, 108
            gfx.fill_rect(bx, by, bw, bh, 12, 16, 26)
            gfx.draw_rect(bx, by, bw, bh, 58, 72, 108)
            # Zero-height reference tick (maps +28 at top, -35 at bottom)
            span = self.HEIGHT_MAX_STRETCH_MM - self.HEIGHT_MAX_CROUCH_MM
            zero_y = by + int((self.HEIGHT_MAX_STRETCH_MM / span) * bh)
            cur_y = by + int(((self.HEIGHT_MAX_STRETCH_MM - self.height_offset_mm) / span) * bh)
            cur_y = max(by + 2, min(by + bh - 2, cur_y))
            if cur_y < zero_y:
                gfx.fill_rect(bx + 2, cur_y, bw - 4, zero_y - cur_y, 0, 230, 118)  # Stretch = green
            elif cur_y > zero_y:
                gfx.fill_rect(bx + 2, zero_y, bw - 4, cur_y - zero_y, 255, 171, 0) # Crouch = amber
            gfx.draw_line(bx - 3, zero_y, bx + bw + 3, zero_y, 210, 225, 245)
            gfx.fill_rect(bx - 1, cur_y - 2, bw + 2, 4, 0, 229, 255)

            ht_tag = "STRETCH" if self.height_offset_mm > 0.3 else ("CROUCH" if self.height_offset_mm < -0.3 else "NORMAL")
            ht_col = (0, 230, 118) if self.height_offset_mm > 0.3 else ((255, 196, 0) if self.height_offset_mm < -0.3 else (210, 225, 245))
            gfx.render_text(f"HT  : {self.height_offset_mm:+5.1f}mm ({ht_tag})", 526, 314, gfx.font_mono, ht_col[0], ht_col[1], ht_col[2], align="center")
            gfx.render_text(f"STRF: {app.rx:+.2f} (L/R Crab)", 526, 336, gfx.font_mono, 210, 225, 245, align="center")
            gfx.render_text("[R3] Reset HT  |  [Y] Pitch", 526, 360, gfx.font_small, 0, 229, 255, align="center")
        else:
            gfx.render_text("R-STICK (PITCH & ROLL)", 526, 164, gfx.font_small, 0, 230, 118, align="center")
            gfx.draw_radar_gauge(526, 244, 54, app.rx, app.ry, (0, 230, 118))
            gfx.render_text(f"PITCH: {pitch_deg:+5.1f} deg", 526, 314, gfx.font_mono, 210, 225, 245, align="center")
            gfx.render_text(f"ROLL : {roll_deg:+5.1f} deg", 526, 336, gfx.font_mono, 210, 225, 245, align="center")
            if abs(self.height_offset_mm) > 0.3:
                gfx.render_text(f"HT:{self.height_offset_mm:+.0f}mm  ([R3] Reset)", 526, 360, gfx.font_small, 255, 196, 0, align="center")
            else:
                gfx.render_text("[Y] Switch: HT + STRAFE", 526, 360, gfx.font_small, 145, 168, 200, align="center")

        # 4. Live DJI CSC Arming / Disarming Progress Overlay
        if self.csc_hold_time > 0.05 and not self.csc_triggered:
            pct = min(1.0, self.csc_hold_time / self.CSC_HOLD_SEC)
            action_txt = f"DISARMING {target_label}..." if cur_armed else f"ARMING {target_label} -> SLEEP..."
            accent = (255, 171, 0) if cur_armed else ((217, 70, 239) if is_swarm else (0, 230, 118))
            ow, oh = 400, 76
            ox = (SCREEN_W - ow) // 2
            oy = 210
            gfx.fill_rect(ox, oy, ow, oh, 12, 16, 28, 245)
            gfx.draw_rect(ox, oy, ow, oh, accent[0], accent[1], accent[2], thickness=2)
            gfx.render_text(
                f"{action_txt}  {int(pct * 100)}%",
                SCREEN_W // 2, oy + 22, gfx.font_title, accent[0], accent[1], accent[2], align="center_both",
            )
            bx, by, bw, bh = ox + 20, oy + 44, ow - 40, 16
            gfx.fill_rect(bx, by, bw, bh, 24, 30, 48)
            gfx.fill_rect(bx, by, int(bw * pct), bh, accent[0], accent[1], accent[2])
            gfx.draw_rect(bx, by, bw, bh, 180, 195, 220)

"""Sub-tab SPEED inside 3. LEG: Split Travel Speed & Constant Air Time + Live Trot Preview."""

import time

from .base import BasePage
from ..constants import SCREEN_W
from ..preview_2d import draw_side_dog_animation, draw_gait_timeline, estimate_swing_req_dps


class SpeedPage(BasePage):
    title = "SPEED"

    def __init__(self):
        self.focus_idx = 0  # 0=Stance, 1=Swing, 2=AirTime, 3=MaxDuty
        self._anim_phase = 0.0
        self._ground_scroll = 0.0
        self._last_t = time.time()

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if dpad_ready and dy != 0:
            self.focus_idx = (self.focus_idx + dy) % 4
            return True
        if dpad_ready and dx != 0:
            if self.focus_idx == 0:
                app.robot.set_servo_speed(app.robot.servo_speed + dx * 15.0)
            elif self.focus_idx == 1:
                app.robot.set_swing_speed(app.robot.swing_speed + dx * 15.0)
            elif self.focus_idx == 2:
                app.robot.set_swing_time_ms(app.robot.swing_time_ms + dx * 10.0)
            elif self.focus_idx == 3:
                app.robot.set_swing_duty(app.robot.swing_duty + dx * 0.02)
            return True
        return False

    def _apply_preset(self, app, stance_spd, swing_spd, air_ms, duty, label):
        with app.robot.lock:
            app.robot.servo_speed = stance_spd
            app.robot.swing_speed = swing_spd
            app.robot.swing_time_ms = air_ms
            app.robot.swing_duty = duty
        app.robot.queue_pose_update(save=True)
        app.show_toast(f"Saved Preset: {label} ({air_ms:.0f}ms air)")

    def render(self, app, gfx, top_y=98):
        now = time.time()
        dt = max(0.0, min(0.08, now - self._last_t))
        self._last_t = now

        with app.robot.lock:
            p = dict(app.robot.linkage)
            ix, iy, iz = app.robot.init_x, app.robot.init_y, app.robot.init_z
            sh, sl = app.robot.step_height, app.robot.stride_length
            curve = app.robot.swing_curve
            stance_spd = app.robot.servo_speed
            swing_spd = app.robot.swing_speed
            air_ms = app.robot.swing_time_ms
            max_duty = app.robot.swing_duty

        speed_factor = max(0.25, min(2.5, stance_spd / 300.0))
        cycle_hz = 1.30 * speed_factor
        air_s = max(0.095, min(0.45, air_ms / 1000.0))
        # Match firmware: never let fast Push speed crush AirT below configured lift time!
        max_cycle = max_duty / air_s
        if cycle_hz > max_cycle:
            cycle_hz = max_cycle
        eff_duty = max(0.14, min(max_duty, air_s * cycle_hz))
        eff_air_ms = (eff_duty / max(0.05, cycle_hz)) * 1000.0
        req_dps = estimate_swing_req_dps(p, ix, iy, iz, sl, sh, curve, eff_air_ms / 1000.0)

        self._anim_phase = (self._anim_phase + cycle_hz * dt) % 1.0
        self._ground_scroll += sl * cycle_hz * 1.25 * dt

        # LEFT COLUMN: Live Real-Time Trotting Dog + 2-Beat Phase Timeline
        vx, vw = 14, 292
        top_h = 190
        draw_side_dog_animation(
            gfx,
            vx, top_y, vw, top_h,
            p=p,
            ix=ix, iy=iy, iz=iz,
            step_h=sh, stride_l=sl,
            swing_curve=curve,
            gait_phase=self._anim_phase,
            swing_duty=eff_duty,
            title="LIVE TROT SPEED & AIR-TIME PREVIEW",
            ground_scroll_mm=self._ground_scroll,
            highlight_swing=True,
            show_arch=True,
        )
        if req_dps <= 550.0:
            req_txt, req_col = f"9G ARCH OK (Need ~{req_dps:.0f} d/s)", (0, 230, 118)
        elif req_dps <= 720.0:
            req_txt, req_col = f"9G FAST (Need ~{req_dps:.0f} d/s)", (255, 196, 0)
        else:
            req_txt, req_col = f"TOO FAST FOR 9G! (~{req_dps:.0f} d/s)", (255, 82, 82)
        gfx.render_text(
            req_txt,
            vx + vw // 2, top_y + top_h - 9, gfx.font_small, req_col[0], req_col[1], req_col[2], align="center_both",
        )

        draw_gait_timeline(
            gfx, vx, top_y + top_h + 6, vw, 400 - (top_y + top_h + 6),
            gait_phase=self._anim_phase,
            swing_duty=eff_duty,
            air_ms=eff_air_ms,
            cycle_hz=cycle_hz,
            stance_spd=stance_spd,
            swing_spd=swing_spd,
        )

        # RIGHT COLUMN: 4 Speed/Timing Sliders + 2x2 Presets + Save Flash
        rx = 314
        rw = SCREEN_W - 14 - rx

        sliders = [
            ("Push", stance_spd, 60.0, 800.0, "{:.0f}d/s", (0, 229, 255), app.robot.set_servo_speed),
            ("Arch", swing_spd, 60.0, 800.0, "{:.0f}d/s", (255, 171, 0), app.robot.set_swing_speed),
            ("AirT", max(95.0, air_ms), 95.0, 450.0, "{:.0f}ms", (236, 72, 153), app.robot.set_swing_time_ms),
            ("Max%", max_duty * 100.0, 20.0, 50.0, "{:.0f}%", (0, 230, 118), lambda v: app.robot.set_swing_duty(v / 100.0)),
        ]

        for idx, (lbl, val, min_v, max_v, fmt, col, setter) in enumerate(sliders):
            ry = top_y + idx * 42
            focused = (self.focus_idx == idx)
            gfx.fill_rect(rx, ry, rw, 36, 24 if not focused else 30, 30 if not focused else 38, 46 if not focused else 58)
            bcol = (255, 214, 0) if focused else (48, 60, 90)
            gfx.draw_rect(rx, ry, rw, 36, bcol[0], bcol[1], bcol[2], thickness=(2 if focused else 1))
            gfx.draw_compact_slider(
                rx + 10, ry + 8, rw - 20, 20,
                lbl, val, min_v, max_v, fmt,
                focused=focused, accent=col, on_change=setter,
                label_w=40, val_w=58,
            )

        presets = [
            ("9g Gentle", 240.0, 800.0, 160.0, 0.36, (120, 144, 156)),
            ("9g Crisp", 320.0, 800.0, 135.0, 0.34, (0, 229, 255)),
            ("9g Fast", 400.0, 800.0, 115.0, 0.32, (0, 230, 118)),
            ("9g Sprint", 480.0, 800.0, 100.0, 0.30, (255, 171, 0)),
        ]
        pw = (rw - 8) // 2
        py0 = top_y + 172
        for idx, (label, p_st, p_sw, p_ms, p_du, col) in enumerate(presets):
            col_i = idx % 2
            row_i = idx // 2
            bx = rx + col_i * (pw + 8)
            by = py0 + row_i * 40
            is_act = (abs(stance_spd - p_st) < 10.0) and (abs(swing_spd - p_sw) < 15.0)
            gfx.draw_interactive_button(
                bx, by, pw, 34, label, active=is_act, active_bg=col, font=gfx.font_small,
                on_click=lambda st=p_st, sw=p_sw, ms=p_ms, du=p_du, lbl=label: self._apply_preset(app, st, sw, ms, du, lbl),
            )

        sy = py0 + 84
        gfx.draw_interactive_button(
            rx, sy, rw, 400 - sy,
            "SAVE SPEED & AIR TIME TO FLASH",
            active=True, active_bg=(0, 230, 118), font=gfx.font_label,
            on_click=lambda: (app.robot.queue_pose_update(save=True), app.show_toast("Speed & Air Time Saved to Flash!")),
        )

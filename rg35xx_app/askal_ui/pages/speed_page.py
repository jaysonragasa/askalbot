"""Page 3: SPLIT TRAVEL SPEED & CONSTANT AIR TIME."""

from .base import BasePage
from ..constants import SCREEN_W


class SpeedPage(BasePage):
    title = "4. SPEED"

    def __init__(self):
        self.focus_idx = 0  # 0=Stance, 1=Swing, 2=AirTime, 3=MaxDuty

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

    def render(self, app, gfx):
        with app.robot.lock:
            stance_spd = app.robot.servo_speed
            swing_spd = app.robot.swing_speed
            air_ms = app.robot.swing_time_ms
            duty = app.robot.swing_duty

        gfx.draw_slider_row(
            14, 72, SCREEN_W - 28, 42,
            "Walk / Push Speed (Stance)", stance_spd, 60.0, 800.0, "deg/s", fmt="{:.0f}",
            focused=(self.focus_idx == 0), accent=(0, 229, 255), on_change=app.robot.set_servo_speed,
        )
        gfx.draw_slider_row(
            14, 120, SCREEN_W - 28, 42,
            "Fast Arch / Swing Speed", swing_spd, 60.0, 800.0, "deg/s", fmt="{:.0f}",
            focused=(self.focus_idx == 1), accent=(255, 171, 0), on_change=app.robot.set_swing_speed,
        )
        gfx.draw_slider_row(
            14, 168, SCREEN_W - 28, 42,
            "Fixed Air Time (Const Arch)", air_ms, 80.0, 450.0, "ms", fmt="{:.0f}",
            focused=(self.focus_idx == 2), accent=(236, 72, 153), on_change=app.robot.set_swing_time_ms,
        )
        gfx.draw_slider_row(
            14, 216, SCREEN_W - 28, 42,
            "Max Trot Arch Ratio", duty * 100.0, 20.0, 50.0, "% Air", fmt="{:.0f}",
            focused=(self.focus_idx == 3), accent=(0, 230, 118), on_change=lambda v: app.robot.set_swing_duty(v / 100.0),
        )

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
            gfx.draw_interactive_button(
                bx, 268, pw, 36, label, active=is_act, active_bg=col, font=gfx.font_small,
                on_click=lambda st=p_st, sw=p_sw, ms=p_ms, du=p_du, lbl=label: self._apply_preset(app, st, sw, ms, du, lbl),
            )

        gfx.draw_interactive_button(
            14, 312, SCREEN_W - 28, 30,
            "SAVE SPEED & CONSTANT AIR TIME TO ROBOT FLASH",
            active=True, active_bg=(0, 230, 118), font=gfx.font_small,
            on_click=lambda: (app.robot.queue_pose_update(save=True), app.show_toast("Speed & Air Time Saved to Flash!")),
        )
        gfx.fill_rect(14, 348, SCREEN_W - 28, 52, 18, 22, 34)
        gfx.draw_rect(14, 348, SCREEN_W - 28, 52, 42, 54, 82)
        overlap_pct = max(0, int(round((0.50 - duty) * 200.0)))
        gfx.render_text(
            f"Fixed Air Time: {air_ms:.0f} ms (Stays constant even at low throttle!)",
            24, 357, gfx.font_mono, 236, 72, 153,
        )
        gfx.render_text(
            f"Push:{stance_spd:.0f} deg/s  |  Arch:{swing_spd:.0f} deg/s  |  4-Foot Overlap: {overlap_pct}%",
            24, 378, gfx.font_mono, 0, 229, 255,
        )

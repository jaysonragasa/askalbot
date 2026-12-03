"""Page 2: STAND POSE DEFAULT POSITIONS & GAIT STRIDE/STEP."""

from .base import BasePage
from ..constants import SCREEN_W


class PosePage(BasePage):
    title = "3. POSE"

    def __init__(self):
        self.focus_idx = 0  # 0..4 sliders, 5=Reset, 6=Save

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if dpad_ready and dy != 0:
            self.focus_idx = (self.focus_idx + dy) % 7
            return True
        if dpad_ready and dx != 0:
            self._nudge(app, self.focus_idx, dx)
            return True
        return False

    def _nudge(self, app, idx, direction):
        with app.robot.lock:
            if idx == 0:
                app.robot.init_x = max(-50.0, min(50.0, app.robot.init_x + direction * 1.0))
            elif idx == 1:
                app.robot.init_y = max(5.0, min(55.0, app.robot.init_y + direction * 0.5))
            elif idx == 2:
                app.robot.init_z = max(-135.0, min(-45.0, app.robot.init_z + direction * 1.0))
            elif idx == 3:
                app.robot.step_height = max(5.0, min(35.0, app.robot.step_height + direction * 1.0))
            elif idx == 4:
                app.robot.stride_length = max(5.0, min(50.0, app.robot.stride_length + direction * 1.0))
        if idx <= 4:
            app.robot.queue_pose_update(save=False)

    def _set_init_x(self, app, v):
        with app.robot.lock:
            app.robot.init_x = round(max(-50.0, min(50.0, v)), 1)
        app.robot.queue_pose_update(save=False)

    def _set_init_y(self, app, v):
        with app.robot.lock:
            app.robot.init_y = round(max(5.0, min(55.0, v)), 1)
        app.robot.queue_pose_update(save=False)

    def _set_init_z(self, app, v):
        with app.robot.lock:
            app.robot.init_z = round(max(-135.0, min(-45.0, v)), 1)
        app.robot.queue_pose_update(save=False)

    def _set_step_h(self, app, v):
        with app.robot.lock:
            app.robot.step_height = round(max(5.0, min(35.0, v)), 0)
        app.robot.queue_pose_update(save=False)

    def _set_stride(self, app, v):
        with app.robot.lock:
            app.robot.stride_length = round(max(5.0, min(50.0, v)), 0)
        app.robot.queue_pose_update(save=False)

    def _reset_defaults(self, app):
        with app.robot.lock:
            app.robot.init_x = 15.0
            app.robot.init_y = 26.5
            app.robot.init_z = -95.0
            app.robot.step_height = 20.0
            app.robot.stride_length = 28.0
        app.robot.queue_pose_update(save=True)
        app.show_toast("Stand Pose Reset to Defaults (15, 26.5, -95)")

    def _save_flash(self, app):
        app.robot.queue_pose_update(save=True)
        app.show_toast("Stand Pose Saved to ESP32 NVS Flash!")

    def render(self, app, gfx):
        gfx.fill_rect(14, 70, SCREEN_W - 28, 28, 36, 28, 16)
        gfx.draw_rect(14, 70, SCREEN_W - 28, 28, 255, 171, 0)
        gfx.render_text(
            "ROBOT CONTROLS DISABLED — Move Mouse with Left Stick + Hold (A) to Drag Sliders",
            SCREEN_W // 2, 84, gfx.font_small, 255, 214, 0, align="center_both",
        )

        with app.robot.lock:
            ix, iy, iz = app.robot.init_x, app.robot.init_y, app.robot.init_z
            sh, sl = app.robot.step_height, app.robot.stride_length

        sliders = [
            ("Initial X (Forward/Back Offset)", ix, -50.0, 50.0, "mm", "{:+.1f}", (0, 229, 255), lambda v: self._set_init_x(app, v)),
            ("Initial Y (Lateral Coxa Spread)", iy, 5.0, 55.0, "mm", "{:.1f}", (0, 229, 255), lambda v: self._set_init_y(app, v)),
            ("Initial Z (Standing Height)", iz, -135.0, -45.0, "mm", "{:.1f}", (0, 229, 255), lambda v: self._set_init_z(app, v)),
            ("Gait Step Lift Height", sh, 5.0, 35.0, "mm", "{:.0f}", (0, 230, 118), lambda v: self._set_step_h(app, v)),
            ("Gait Stride Length", sl, 5.0, 50.0, "mm", "{:.0f}", (0, 230, 118), lambda v: self._set_stride(app, v)),
        ]

        for idx, (title, val, min_v, max_v, unit, fmt, col, setter) in enumerate(sliders):
            ry = 106 + idx * 48
            gfx.draw_slider_row(
                14, ry, SCREEN_W - 28, 42, title, val, min_v, max_v, unit,
                fmt=fmt, focused=(self.focus_idx == idx), accent=col, on_change=setter,
            )

        by = 356
        gfx.draw_interactive_button(
            14, by, 296, 40, "RESET DEFAULT STAND POSE (15, 26.5, -95)",
            focused=(self.focus_idx == 5), active_bg=(255, 171, 0), font=gfx.font_label,
            on_click=lambda: self._reset_defaults(app),
        )
        gfx.draw_interactive_button(
            330, by, 296, 40, "SAVE POSE TO ROBOT FLASH",
            active=True, focused=(self.focus_idx == 6), active_bg=(0, 230, 118), font=gfx.font_label,
            on_click=lambda: self._save_flash(app),
        )

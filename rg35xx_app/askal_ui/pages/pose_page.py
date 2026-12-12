"""Sub-tab POSE inside 3. LEG: Stand Pose & Gait Geometry (0.1mm Step) + Live POSE/TROT Preview."""

import time

from .base import BasePage
from ..constants import SCREEN_W
from ..preview_2d import draw_side_dog_animation, draw_front_stance_preview


class PosePage(BasePage):
    title = "POSE"

    def __init__(self):
        self.focus_idx = 0  # 0..4 sliders, 5=Reset, 6=Save
        self.preview_trot = False  # False = static POSE stance, True = animated TROT!
        self._anim_phase = 0.0
        self._ground_scroll = 0.0
        self._last_t = time.time()

    def _toggle_preview_mode(self, app):
        self.preview_trot = not self.preview_trot
        app.sound.play_tick(2 if self.preview_trot else 1)
        app.show_toast("Preview Mode: TROT Animation" if self.preview_trot else "Preview Mode: Static POSE")

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if app.just_pressed("Y"):
            self._toggle_preview_mode(app)
        if dpad_ready and dy != 0:
            self.focus_idx = (self.focus_idx + dy) % 7
            return True
        if dpad_ready and dx != 0:
            self._nudge(app, self.focus_idx, dx)
            return True
        return False

    def _nudge(self, app, idx, direction):
        step = 0.1
        with app.robot.lock:
            if idx == 0:
                app.robot.init_x = round(max(-50.0, min(50.0, app.robot.init_x + direction * step)), 1)
            elif idx == 1:
                app.robot.init_y = round(max(5.0, min(55.0, app.robot.init_y + direction * step)), 1)
            elif idx == 2:
                app.robot.init_z = round(max(-135.0, min(-45.0, app.robot.init_z + direction * step)), 1)
            elif idx == 3:
                app.robot.step_height = round(max(5.0, min(35.0, app.robot.step_height + direction * step)), 1)
            elif idx == 4:
                app.robot.stride_length = round(max(5.0, min(100.0, app.robot.stride_length + direction * step)), 1)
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
            app.robot.step_height = round(max(5.0, min(35.0, v)), 1)
        app.robot.queue_pose_update(save=False)

    def _set_stride(self, app, v):
        with app.robot.lock:
            app.robot.stride_length = round(max(5.0, min(100.0, v)), 1)
        app.robot.queue_pose_update(save=False)

    def _reset_defaults(self, app):
        with app.robot.lock:
            app.robot.init_x = 15.0
            app.robot.init_y = 26.5
            app.robot.init_z = -95.0
            app.robot.step_height = 20.0
            app.robot.stride_length = 28.0
        app.robot.queue_pose_update(save=True)
        app.show_toast("Stand Pose Reset to Defaults (15.0, 26.5, -95.0)")

    def _save_flash(self, app):
        app.robot.queue_pose_update(save=True)
        app.show_toast("Stand Pose Saved to ESP32 NVS Flash!")

    def render(self, app, gfx, top_y=98):
        now = time.time()
        dt = max(0.0, min(0.08, now - self._last_t))
        self._last_t = now

        with app.robot.lock:
            p = dict(app.robot.linkage)
            ix, iy, iz = app.robot.init_x, app.robot.init_y, app.robot.init_z
            sh, sl = app.robot.step_height, app.robot.stride_length
            curve = app.robot.swing_curve
            duty = app.robot.swing_duty

        if self.preview_trot:
            demo_hz = 0.90
            self._anim_phase = (self._anim_phase + demo_hz * dt) % 1.0
            self._ground_scroll += sl * demo_hz * dt

        # ---------------------------------------------------------------------
        # LEFT COLUMN: Live Side-View (POSE / TROT Toggle) + Front-View Spread
        # ---------------------------------------------------------------------
        vx, vw = 14, 292
        top_h = 190
        ik_ok = draw_side_dog_animation(
            gfx,
            vx, top_y, vw, top_h,
            p=p,
            ix=ix, iy=iy, iz=iz,
            step_h=sh, stride_l=sl,
            swing_curve=curve,
            gait_phase=self._anim_phase,
            swing_duty=max(0.20, min(0.45, duty)),
            title="LIVE POSE PREVIEW" if not self.preview_trot else "LIVE TROT PREVIEW",
            ground_scroll_mm=self._ground_scroll if self.preview_trot else 0.0,
            highlight_swing=True,
            show_arch=True,
            animate_trot=self.preview_trot,
            title_align="left_mid",
            title_x=vx + 8,
        )

        # Clickable [POSE / TROT] toggle button inside Live Preview header!
        btn_w, btn_h = 92, 18
        btn_x = vx + vw - btn_w - 5
        btn_y = top_y + 2
        gfx.draw_interactive_button(
            btn_x, btn_y, btn_w, btn_h,
            "MODE: TROT" if self.preview_trot else "MODE: POSE",
            active=self.preview_trot,
            active_bg=(0, 230, 118),
            active_fg=(10, 16, 24),
            idle_bg=(32, 46, 74),
            font=gfx.font_small,
            on_click=lambda: self._toggle_preview_mode(app),
        )

        st_col = (0, 230, 118) if ik_ok else (255, 82, 82)
        st_txt = "IK OK" if ik_ok else "IK LIMIT!"
        gfx.render_text(
            f"X:{ix:+.1f}  Z:{iz:.1f}  Arch:{sl:.1f}x{sh:.1f}  [{st_txt}]",
            vx + vw // 2, top_y + top_h - 9, gfx.font_small, st_col[0], st_col[1], st_col[2], align="center_both",
        )

        draw_front_stance_preview(gfx, vx, top_y + top_h + 6, vw, 400 - (top_y + top_h + 6), p=p, iy=iy, iz=iz)

        # ---------------------------------------------------------------------
        # RIGHT COLUMN: 5 Fine-Step (0.1mm) Sliders + Reset / Save Buttons
        # ---------------------------------------------------------------------
        rx = 314
        rw = SCREEN_W - 14 - rx

        sliders = [
            ("Init X", ix, -50.0, 50.0, "{:+.1f}mm", (0, 229, 255), lambda v: self._set_init_x(app, v)),
            ("Init Y", iy, 5.0, 55.0, "{:.1f}mm", (0, 229, 255), lambda v: self._set_init_y(app, v)),
            ("Init Z", iz, -135.0, -45.0, "{:.1f}mm", (0, 229, 255), lambda v: self._set_init_z(app, v)),
            ("Step H", sh, 5.0, 35.0, "{:.1f}mm", (0, 230, 118), lambda v: self._set_step_h(app, v)),
            ("Stride", sl, 5.0, 100.0, "{:.1f}mm", (0, 230, 118), lambda v: self._set_stride(app, v)),
        ]

        for idx, (lbl, val, min_v, max_v, fmt, col, setter) in enumerate(sliders):
            ry = top_y + idx * 48
            focused = (self.focus_idx == idx)
            gfx.fill_rect(rx, ry, rw, 42, 24 if not focused else 30, 30 if not focused else 38, 46 if not focused else 58)
            bcol = (255, 214, 0) if focused else (48, 60, 90)
            gfx.draw_rect(rx, ry, rw, 42, bcol[0], bcol[1], bcol[2], thickness=(2 if focused else 1))
            gfx.draw_compact_slider(
                rx + 10, ry + 11, rw - 20, 20,
                lbl, val, min_v, max_v, fmt,
                focused=focused, accent=col, on_change=setter,
                label_w=46, val_w=64,
            )

        by = top_y + 246
        bh = 400 - by
        gfx.draw_interactive_button(
            rx, by, 146, bh, "RESET DEFAULTS",
            focused=(self.focus_idx == 5), active_bg=(255, 171, 0), font=gfx.font_small,
            on_click=lambda: self._reset_defaults(app),
        )
        gfx.draw_interactive_button(
            rx + 154, by, rw - 154, bh, "SAVE TO FLASH",
            active=True, focused=(self.focus_idx == 6), active_bg=(0, 230, 118), font=gfx.font_small,
            on_click=lambda: self._save_flash(app),
        )

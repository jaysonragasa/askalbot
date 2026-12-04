"""Page 5: 12-SERVO CALIBRATION (Per-Leg Test Angle, Trim Offset & Invert)."""

from .base import BasePage
from ..constants import SCREEN_W


class CalibPage(BasePage):
    title = "4. CALIB"

    def __init__(self):
        self.leg_idx = 0    # 0=FL, 1=FR, 2=RL, 3=RR
        self.focus_idx = 0  # 0..5 across the 3 joints

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if app.just_pressed("L1"):
            self.leg_idx = (self.leg_idx - 1) % 4
        elif app.just_pressed("R1"):
            self.leg_idx = (self.leg_idx + 1) % 4

        if dpad_ready and dy != 0:
            self.focus_idx = (self.focus_idx + dy) % 6
            return True
        if dpad_ready and dx != 0:
            self._nudge(app, self.focus_idx, dx)
            return True
        return False

    def _nudge(self, app, idx, direction):
        j_idx = idx // 2
        is_offset = (idx % 2) == 1
        with app.robot.lock:
            jd = app.robot.legs[self.leg_idx][j_idx]
            if not is_offset:
                jd["angle"] = max(0.0, min(180.0, jd["angle"] + direction * 2.0))
            else:
                jd["offset"] = max(-90.0, min(90.0, jd["offset"] + direction * 0.5))
        app.robot.queue_calib_update(self.leg_idx, j_idx, raw_mode=(not is_offset))

    def _toggle_invert(self, app, j_idx):
        with app.robot.lock:
            jd = app.robot.legs[self.leg_idx][j_idx]
            jd["invert"] = not jd["invert"]
        app.robot.queue_calib_update(self.leg_idx, j_idx, raw_mode=False)

    def _set_angle(self, app, j_idx, val):
        with app.robot.lock:
            jd = app.robot.legs[self.leg_idx][j_idx]
            jd["angle"] = round(max(0.0, min(180.0, val)), 0)
        app.robot.queue_calib_update(self.leg_idx, j_idx, raw_mode=True)

    def _set_offset(self, app, j_idx, val):
        with app.robot.lock:
            jd = app.robot.legs[self.leg_idx][j_idx]
            jd["offset"] = round(max(-90.0, min(90.0, round(val * 2.0) / 2.0)), 1)
        app.robot.queue_calib_update(self.leg_idx, j_idx, raw_mode=False)

    def _all_servos_90(self, app):
        with app.robot.lock:
            for l_i in range(4):
                for j_i in range(3):
                    app.robot.legs[l_i][j_i]["angle"] = 90.0
        app.robot.set_mode_async("CALIB", reset90=True)
        app.show_toast("All 12 Servos Commanded to 90° Zero Reference")

    def render(self, app, gfx):
        leg_titles = [
            "FL (Front-Left)",
            "FR (Front-Right)",
            "RL (Rear-Left)",
            "RR (Rear-Right)",
        ]
        tab_w = (SCREEN_W - 28 - 12) // 4
        for l_idx, l_name in enumerate(leg_titles):
            lx = 14 + l_idx * (tab_w + 4)
            gfx.draw_interactive_button(
                lx, 70, tab_w, 28, l_name,
                active=(self.leg_idx == l_idx), active_bg=(255, 171, 0), font=gfx.font_small,
                on_click=lambda idx=l_idx: setattr(self, "leg_idx", idx),
            )

        joint_names = ["COXA (Hip)", "FEMUR (Bottom)", "TIBIA (Top)"]
        for j_idx in range(3):
            cy = 104 + j_idx * 86
            gfx.fill_rect(14, cy, SCREEN_W - 28, 80, 18, 22, 34)
            gfx.draw_rect(14, cy, SCREEN_W - 28, 80, 42, 54, 82)

            with app.robot.lock:
                jd = dict(app.robot.legs[self.leg_idx][j_idx])

            gfx.render_text(
                f"{joint_names[j_idx]} [Pin {jd['pin']}]",
                24, cy + 16, gfx.font_label, 0, 229, 255, align="left_mid",
            )

            gfx.draw_interactive_button(
                200, cy + 5, 84, 22, f"INV: {'ON' if jd['invert'] else 'OFF'}",
                active=jd["invert"], active_bg=(255, 64, 129), active_fg=(255, 255, 255),
                font=gfx.font_small, on_click=lambda j=j_idx: self._toggle_invert(app, j),
            )
            gfx.draw_interactive_button(
                292, cy + 5, 78, 22, "Test 90°",
                active=(abs(jd["angle"] - 90.0) < 0.5), active_bg=(0, 229, 255),
                font=gfx.font_small, on_click=lambda j=j_idx: self._set_angle(app, j, 90.0),
            )
            gfx.draw_interactive_button(
                378, cy + 5, 78, 22, "Trim 0°",
                active=(abs(jd["offset"]) < 0.2), active_bg=(0, 230, 118),
                font=gfx.font_small, on_click=lambda j=j_idx: self._set_offset(app, j, 0.0),
            )
            gfx.render_text(
                f"PWM:{jd['minUs']}-{jd['maxUs']}",
                614, cy + 16, gfx.font_small, 145, 160, 185, align="right_mid",
            )

            gfx.draw_compact_slider(
                24, cy + 31, 286, 20, "Test", jd["angle"], 0.0, 180.0, "{:.0f}°",
                focused=(self.focus_idx == j_idx * 2), accent=(0, 229, 255),
                on_change=lambda v, j=j_idx: self._set_angle(app, j, v),
                label_w=34, val_w=46,
            )
            gfx.draw_compact_slider(
                326, cy + 31, 288, 20, "Trim", jd["offset"], -90.0, 90.0, "{:+.1f}°",
                focused=(self.focus_idx == j_idx * 2 + 1), accent=(0, 230, 118),
                on_change=lambda v, j=j_idx: self._set_offset(app, j, v),
                label_w=34, val_w=48,
            )

            gfx.draw_interactive_button(
                24, cy + 54, 42, 20, "-1°", font=gfx.font_small,
                on_click=lambda j=j_idx, cur=jd["angle"]: self._set_angle(app, j, cur - 1.0),
            )
            gfx.draw_interactive_button(
                70, cy + 54, 42, 20, "+1°", font=gfx.font_small,
                on_click=lambda j=j_idx, cur=jd["angle"]: self._set_angle(app, j, cur + 1.0),
            )
            gfx.draw_interactive_button(
                326, cy + 54, 46, 20, "-0.5°", font=gfx.font_small,
                on_click=lambda j=j_idx, cur=jd["offset"]: self._set_offset(app, j, cur - 0.5),
            )
            gfx.draw_interactive_button(
                376, cy + 54, 46, 20, "+0.5°", font=gfx.font_small,
                on_click=lambda j=j_idx, cur=jd["offset"]: self._set_offset(app, j, cur + 0.5),
            )

        gfx.draw_interactive_button(
            14, 366, 296, 34, "ALL 12 SERVOS -> 90° ZERO POSE",
            active_bg=(0, 229, 255), font=gfx.font_label,
            on_click=lambda: self._all_servos_90(app),
        )
        gfx.draw_interactive_button(
            330, 366, 296, 34, "SAVE CALIBRATION TO FLASH",
            active=True, active_bg=(0, 230, 118), font=gfx.font_label,
            on_click=lambda: (app.robot.save_calib_flash_async(), app.show_toast("All 12 Servo Calibrations Saved to Flash!")),
        )

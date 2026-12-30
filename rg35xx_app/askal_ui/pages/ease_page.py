"""Sub-tab EASE inside 3. LEG: Easing Curves & Live Animated Graphs."""

import time

from .base import BasePage
from ..constants import SCREEN_W, CURVE_NAMES, eval_swing_curve


class EasePage(BasePage):
    title = "EASE"

    def __init__(self):
        self.focus_idx = 0  # 0..4 curves, 5=InputEase, 6=AirTime

    def _select_curve(self, app, idx):
        chosen = app.robot.set_swing_curve(idx)
        app.show_toast(f"Swing Curve: {CURVE_NAMES[chosen]}")

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if dpad_ready and dy != 0:
            self.focus_idx = (self.focus_idx + dy) % 7
            return True
        if dpad_ready and dx != 0:
            if self.focus_idx < 5:
                self._select_curve(app, (app.robot.swing_curve + dx) % 5)
            elif self.focus_idx == 5:
                app.robot.set_input_ease(app.robot.input_ease + dx * 0.05)
            elif self.focus_idx == 6:
                app.robot.set_swing_time_ms(app.robot.swing_time_ms + dx * 10.0)
            return True
        return False

    def render(self, app, gfx, top_y=98):
        with app.robot.lock:
            curve = app.robot.swing_curve
            air_ms = app.robot.swing_time_ms
            in_ease = app.robot.input_ease

        gx, gw = 14, 320
        g1y, g1h = top_y, 148
        g2y = g1y + g1h + 6
        g2h = 400 - g2y

        # 1. TOP GRAPH: Foot Swing Arch Trajectory X(s) & Z(s) + Animated Foot Dot
        gfx.fill_rect(gx, g1y, gw, g1h, 10, 14, 24)
        gfx.draw_rect(gx, g1y, gw, g1h, 45, 58, 88)
        gfx.render_text("FOOT ARCH: X(Cyan) & Z(Green)", gx + 8, g1y + 6, gfx.font_small, 0, 229, 255)

        px0, py0 = gx + 14, g1y + 22
        pw, ph = gw - 28, g1h - 42
        gfx.fill_rect(px0, py0, pw, ph, 14, 18, 30)
        gfx.draw_rect(px0, py0, pw, ph, 34, 44, 68)
        gfx.draw_line(px0 + pw // 2, py0, px0 + pw // 2, py0 + ph, 26, 34, 52)
        gfx.draw_line(px0, py0 + ph // 2, px0 + pw, py0 + ph // 2, 26, 34, 52)

        steps = 48
        prev_x_pt = None
        prev_z_pt = None
        for i in range(steps + 1):
            s = i / float(steps)
            sx, sz = eval_swing_curve(curve, s)
            cx_pt = px0 + int(s * pw)
            cy_x = py0 + ph - 4 - int(sx * (ph - 8))
            cy_z = py0 + ph - 4 - int(sz * (ph - 8))
            if prev_x_pt is not None:
                gfx.draw_thick_line(prev_x_pt[0], prev_x_pt[1], cx_pt, cy_x, 2, 56, 189, 248)
                gfx.draw_thick_line(prev_z_pt[0], prev_z_pt[1], cx_pt, cy_z, 2, 34, 197, 94)
            prev_x_pt = (cx_pt, cy_x)
            prev_z_pt = (cx_pt, cy_z)

        cycle_s = (air_ms + 350.0) / 1000.0
        t_in_cycle = time.time() % cycle_s
        s_anim = min(1.0, (t_in_cycle * 1000.0) / max(40.0, air_ms))
        ax, az = eval_swing_curve(curve, s_anim)
        dot_x = px0 + int(ax * pw)
        dot_y = py0 + ph - 4 - int(az * (ph - 8))
        gfx.fill_circle(dot_x, dot_y, 6, 250, 204, 21)
        gfx.draw_circle(dot_x, dot_y, 6, 255, 255, 255, thickness=1)

        gfx.render_text(
            f"Dot = {air_ms:.0f}ms Air  |  {CURVE_NAMES[curve]}",
            gx + gw // 2, g1y + g1h - 10, gfx.font_small, 250, 204, 21, align="center_both",
        )

        # 2. BOTTOM GRAPH: Joystick / Tilt Step Response 0 -> 100% over 500ms
        gfx.fill_rect(gx, g2y, gw, g2h, 10, 14, 24)
        gfx.draw_rect(gx, g2y, gw, g2h, 45, 58, 88)
        gfx.render_text("JOYSTICK RAMP (0->100% / 500ms)", gx + 8, g2y + 6, gfx.font_small, 192, 132, 252)

        p2x, p2y = gx + 14, g2y + 22
        p2w, p2h = gw - 28, g2h - 42
        gfx.fill_rect(p2x, p2y, p2w, p2h, 14, 18, 30)
        gfx.draw_rect(p2x, p2y, p2w, p2h, 34, 44, 68)
        gfx.draw_line(p2x, p2y + 8, p2x + p2w, p2y + 8, 70, 82, 110)

        alpha = 1.0 - max(0.0, min(1.0, in_ease)) * 0.88
        val = 0.0
        rise_ms = 20
        prev_r = None
        for k in range(26):
            rx_pt = p2x + int((k / 25.0) * p2w)
            ry_pt = p2y + p2h - 4 - int(val * (p2h - 12))
            if prev_r is not None:
                gfx.draw_thick_line(prev_r[0], prev_r[1], rx_pt, ry_pt, 2, 168, 85, 247)
            prev_r = (rx_pt, ry_pt)
            if val < 0.95:
                rise_ms = (k + 1) * 20
            val += (1.0 - val) * alpha

        if in_ease <= 0.01:
            rise_ms = 20
        gfx.render_text(
            f"Smooth: {int(round(in_ease * 100))}%  |  95% Rise: ~{rise_ms} ms",
            gx + gw // 2, g2y + g2h - 10, gfx.font_small, 192, 132, 252, align="center_both",
        )

        # RIGHT SIDE: Curve Selector & Easing Sliders
        rx = 342
        rw = SCREEN_W - 14 - rx
        for idx, cname in enumerate(CURVE_NAMES):
            by = top_y + idx * 31
            is_sel = (curve == idx)
            gfx.draw_interactive_button(
                rx, by, rw, 27, cname,
                active=is_sel,
                focused=(self.focus_idx == idx),
                active_bg=(0, 229, 255) if idx > 0 else (148, 163, 184),
                font=gfx.font_small,
                on_click=lambda c_i=idx: self._select_curve(app, c_i),
            )

        sy1 = top_y + 158
        gfx.fill_rect(rx, sy1, rw, 38, 18, 22, 34)
        b1 = (255, 214, 0) if self.focus_idx == 5 else (42, 54, 82)
        gfx.draw_rect(rx, sy1, rw, 38, b1[0], b1[1], b1[2], thickness=(2 if self.focus_idx == 5 else 1))
        gfx.draw_compact_slider(
            rx + 10, sy1 + 9, rw - 20, 20, "Joy%", in_ease * 100.0, 0.0, 100.0, "{:.0f}%",
            focused=(self.focus_idx == 5), accent=(168, 85, 247),
            on_change=lambda v: app.robot.set_input_ease(v / 100.0),
            label_w=36, val_w=44,
        )

        sy2 = sy1 + 44
        gfx.fill_rect(rx, sy2, rw, 38, 18, 22, 34)
        b2 = (255, 214, 0) if self.focus_idx == 6 else (42, 54, 82)
        gfx.draw_rect(rx, sy2, rw, 38, b2[0], b2[1], b2[2], thickness=(2 if self.focus_idx == 6 else 1))
        gfx.draw_compact_slider(
            rx + 10, sy2 + 9, rw - 20, 20, "Air", max(95.0, air_ms), 95.0, 450.0, "{:.0f}ms",
            focused=(self.focus_idx == 6), accent=(236, 72, 153),
            on_change=app.robot.set_swing_time_ms,
            label_w=36, val_w=44,
        )

        btn_y = sy2 + 44
        gfx.draw_interactive_button(
            rx, btn_y, rw, 400 - btn_y, "SAVE EASING TO FLASH",
            active=True, active_bg=(0, 230, 118), font=gfx.font_small,
            on_click=lambda: (app.robot.queue_pose_update(save=True), app.show_toast("Easing Curve & Air Time Saved to Flash!")),
        )

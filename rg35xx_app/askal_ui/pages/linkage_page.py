"""Page 7: 4-BAR LINKAGE & CHASSIS GEOMETRY + LIVE GRAPHICAL SCHEMATIC."""

import math

from .base import BasePage
from ..constants import SCREEN_W


class LinkagePage(BasePage):
    title = "5. 4-BAR"

    SPECS = [
        ("Femur", "femur", 40.0, 140.0, 0.1, "{:.1f}", (56, 189, 248), 1),
        ("Tibia", "tibia", 40.0, 150.0, 0.1, "{:.1f}", (34, 197, 94), 1),
        ("Horn",  "horn",  10.0, 50.0,  0.1, "{:.1f}", (236, 72, 153), 1),
        ("Rod",   "rod",   40.0, 160.0, 0.1, "{:.1f}", (245, 158, 11), 1),
        ("Cowbl", "cowbell", 15.0, 80.0, 0.1, "{:.1f}", (249, 115, 22), 1),
        ("Coxa",  "coxa",  10.0, 50.0,  0.1, "{:.2f}", (148, 163, 184), 2),
        ("S2_X",  "s2x",  -50.0, 50.0,  0.1, "{:+.1f}", (236, 72, 153), 1),
        ("S2_Y",  "s2y",  -50.0, 50.0,  0.1, "{:+.1f}", (236, 72, 153), 1),
        ("BodyL", "bodyL", 80.0, 400.0, 1.0, "{:.1f}", (0, 229, 255), 1),
        ("BodyW", "bodyW", 50.0, 280.0, 1.0, "{:.1f}", (0, 230, 118), 1),
    ]

    def __init__(self):
        self.focus_idx = 0  # 0..9 sliders, 10=Reset, 11=Save

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        total = len(self.SPECS) + 2
        if dpad_ready and dy != 0:
            self.focus_idx = (self.focus_idx + dy) % total
            return True
        if dpad_ready and dx != 0:
            if 0 <= self.focus_idx < len(self.SPECS):
                _, key, mn, mx, step, _, _, dec = self.SPECS[self.focus_idx]
                with app.robot.lock:
                    cur = app.robot.linkage.get(key, mn)
                app.robot.set_linkage_param(key, cur + dx * step, mn, mx, dec)
            return True
        return False

    def _reset_defaults(self, app):
        with app.robot.lock:
            app.robot.linkage = {
                "coxa": 26.53,
                "femur": 80.0,
                "tibia": 88.0,
                "horn": 26.0,
                "rod": 100.0,
                "cowbell": 45.1,
                "s2x": 20.0,
                "s2y": 20.0,
                "bodyL": 243.0,
                "bodyW": 133.2,
            }
        app.robot.queue_linkage_update(save=True)
        app.show_toast("4-Bar & Chassis Reset to Default Dimensions!")

    def _save_flash(self, app):
        app.robot.queue_linkage_update(save=True)
        app.show_toast("4-Bar & Chassis Dimensions Saved to Flash!")

    def render(self, app, gfx):
        with app.robot.lock:
            p = dict(app.robot.linkage)
            ix, iy, iz = app.robot.init_x, app.robot.init_y, app.robot.init_z

        # 1. Left Side: Live 2D Graphical 4-Bar Linkage Schematic
        vx, vy, vw, vh = 14, 70, 280, 330
        gfx.fill_rect(vx, vy, vw, vh, 10, 14, 24)
        gfx.draw_rect(vx, vy, vw, vh, 45, 58, 88)
        gfx.render_text("4-BAR LIVE SCHEMATIC", vx + vw // 2, vy + 8, gfx.font_small, 0, 229, 255, align="center")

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

        scale = 1.18
        ox = vx + vw * 0.48
        oy = vy + 106

        def to_px(mm_x, mm_y):
            px = max(vx + 6, min(vx + vw - 6, ox + mm_x * scale))
            py = max(vy + 24, min(vy + vh - 60, oy - mm_y * scale))
            return int(px), int(py)

        for g in (-80, -40, 0, 40, 80):
            gx, _ = to_px(g, 0)
            gfx.draw_line(gx, vy + 24, gx, vy + vh - 60, 22, 28, 44)
        for g in (-120, -80, -40, 0, 40):
            _, gy = to_px(0, g)
            gfx.draw_line(vx + 6, gy, vx + vw - 6, gy, 22, 28, 44)

        p_s1 = to_px(0.0, 0.0)
        p_s2 = to_px(p["s2x"], p["s2y"])
        p_k = to_px(kx, ky)
        p_f = to_px(fx, fy)
        p_c = to_px(cx_pin, cy_pin)
        p_h = to_px(hx, hy)

        gfx.draw_line(vx + 8, p_f[1], vx + vw - 8, p_f[1], 56, 72, 102)
        gfx.draw_line(p_s1[0], p_s1[1], p_s2[0], p_s2[1], 110, 125, 155)

        gfx.draw_thick_line(p_s1[0], p_s1[1], p_k[0], p_k[1], 5, 56, 189, 248)
        gfx.draw_thick_line(p_k[0], p_k[1], p_f[0], p_f[1], 5, 34, 197, 94)
        gfx.draw_thick_line(p_k[0], p_k[1], p_c[0], p_c[1], 4, 249, 115, 22)
        gfx.draw_thick_line(p_s2[0], p_s2[1], p_h[0], p_h[1], 4, 236, 72, 153)
        gfx.draw_thick_line(p_h[0], p_h[1], p_c[0], p_c[1], 3, 245, 158, 11)

        gfx.fill_circle(p_s1[0], p_s1[1], 6, 56, 189, 248)
        gfx.fill_circle(p_s2[0], p_s2[1], 6, 236, 72, 153)
        gfx.fill_circle(p_k[0], p_k[1], 4, 230, 235, 245)
        gfx.fill_circle(p_c[0], p_c[1], 4, 249, 115, 22)
        gfx.fill_circle(p_h[0], p_h[1], 4, 245, 158, 11)
        gfx.fill_circle(p_f[0], p_f[1], 5, 34, 197, 94)

        gfx.render_text("S1", p_s1[0] - 16, p_s1[1] - 6, gfx.font_small, 56, 189, 248)
        gfx.render_text("S2", p_s2[0] + 8, p_s2[1] - 6, gfx.font_small, 236, 72, 153)
        gfx.render_text("F", p_f[0] + 8, p_f[1] - 6, gfx.font_small, 34, 197, 94)

        gfx.draw_line(vx + 6, vy + vh - 58, vx + vw - 6, vy + vh - 58, 38, 48, 72)
        fem_deg = 180.0 + math.degrees(theta_f)
        tib_deg = 45.0 + math.degrees(theta_h)
        st_ok = leg_ok and rod_ok
        st_col = (0, 230, 118) if st_ok else (255, 82, 82)
        st_txt = "IK OK" if st_ok else "BIND/LIMIT!"
        gfx.render_text(
            f"Fem:{fem_deg:5.1f}  Tib:{tib_deg:5.1f}  [{st_txt}]",
            vx + vw // 2, vy + vh - 48, gfx.font_mono, st_col[0], st_col[1], st_col[2], align="center",
        )
        gfx.render_text(
            f"Body L:{p.get('bodyL', 243.0):.1f}mm  W:{p.get('bodyW', 133.2):.1f}mm",
            vx + vw // 2, vy + vh - 30, gfx.font_small, 0, 229, 255, align="center",
        )
        gfx.render_text("Cyan:Femur Grn:Tibia Pink:Horn Amb:Rod", vx + vw // 2, vy + vh - 16, gfx.font_small, 170, 185, 210, align="center")

        # 2. Right Side: 10 Compact Editable 4-Bar & Chassis Sliders (y=70..359)
        rx = 302
        rw = SCREEN_W - 14 - rx
        for idx, (lbl, key, mn, mx, _step, fmt, col, dec) in enumerate(self.SPECS):
            ry = 70 + idx * 29
            gfx.fill_rect(rx, ry, rw, 26, 18, 22, 34)
            bcol = (255, 214, 0) if self.focus_idx == idx else (42, 54, 82)
            gfx.draw_rect(rx, ry, rw, 26, bcol[0], bcol[1], bcol[2], thickness=(2 if self.focus_idx == idx else 1))
            gfx.draw_compact_slider(
                rx + 10, ry + 3, rw - 20, 20, lbl, p.get(key, mn), mn, mx, fmt,
                focused=(self.focus_idx == idx), accent=col,
                on_change=lambda v, k=key, lo=mn, hi=mx, d=dec: app.robot.set_linkage_param(k, v, lo, hi, d),
                label_w=46, val_w=46,
            )

        gfx.draw_interactive_button(
            rx, 366, 154, 34, "RESET DEFAULTS",
            focused=(self.focus_idx == 10), active_bg=(255, 171, 0), font=gfx.font_small,
            on_click=lambda: self._reset_defaults(app),
        )
        gfx.draw_interactive_button(
            rx + 162, 366, rw - 162, 34, "SAVE TO FLASH",
            active=True, focused=(self.focus_idx == 11), active_bg=(0, 230, 118), font=gfx.font_small,
            on_click=lambda: self._save_flash(app),
        )

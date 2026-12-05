"""Page 8: SCR — Robot OLED Screen Control (Status vs Animated EVE Eyes, Moods, Scanlines, 180° Flip)."""

import math
import time
import random

from .base import BasePage
from ..constants import SCREEN_W


def _fill_round_rect(gfx, x, y, w, h, r, col):
    """Draw a smooth filled rounded rectangle matching Adafruit_GFX::fillRoundRect."""
    w = int(round(w))
    h = int(round(h))
    if w <= 0 or h <= 0:
        return
    r = max(0, min(int(round(r)), w // 2, h // 2))
    cr, cg, cb = col
    if r <= 0:
        gfx.fill_rect(x, y, w, h, cr, cg, cb)
        return
    gfx.fill_rect(x + r, y, w - 2 * r, h, cr, cg, cb)
    gfx.fill_rect(x, y + r, w, h - 2 * r, cr, cg, cb)
    gfx.fill_circle(x + r, y + r, r, cr, cg, cb)
    gfx.fill_circle(x + w - r - 1, y + r, r, cr, cg, cb)
    gfx.fill_circle(x + r, y + h - r - 1, r, cr, cg, cb)
    gfx.fill_circle(x + w - r - 1, y + h - r - 1, r, cr, cg, cb)


def _fill_clipped_circle(gfx, cx, cy, r, clip_x, clip_y, clip_w, clip_h, col):
    """Draw a filled circle clipped strictly inside the OLED glass bounds."""
    if r <= 0:
        return
    cr, cg, cb = col
    y_min = max(clip_y, int(cy - r))
    y_max = min(clip_y + clip_h - 1, int(cy + r))
    x_lo_bound = clip_x
    x_hi_bound = clip_x + clip_w
    r2 = r * r
    for py in range(y_min, y_max + 1):
        dy = py - cy
        rem = r2 - dy * dy
        if rem < 0:
            continue
        dx = int(math.sqrt(rem))
        x0 = max(x_lo_bound, int(cx - dx))
        x1 = min(x_hi_bound, int(cx + dx + 1))
        if x1 > x0:
            gfx.fill_rect(x0, py, x1 - x0, 1, cr, cg, cb)


def _fill_clipped_rect(gfx, x, y, w, h, clip_x, clip_y, clip_w, clip_h, col):
    x0 = max(clip_x, int(x))
    y0 = max(clip_y, int(y))
    x1 = min(clip_x + clip_w, int(x + w))
    y1 = min(clip_y + clip_h, int(y + h))
    if x1 > x0 and y1 > y0:
        gfx.fill_rect(x0, y0, x1 - x0, y1 - y0, col[0], col[1], col[2])


def _fill_angry_brow(gfx, ex, ey, ew, brow_drop, slant_right, clip_x, clip_y, clip_w, clip_h, col):
    """Carve an inward-slanted V-brow triangle across the top of an eye."""
    if brow_drop <= 0 or ew <= 0:
        return
    cr, cg, cb = col
    for dy in range(brow_drop + 1):
        py = ey + dy
        if py < clip_y or py >= clip_y + clip_h:
            continue
        frac = dy / float(max(1, brow_drop))
        if slant_right:
            # Left eye: top edge full width, bottom vertex at right (inner) edge
            x0 = int(ex + ew * frac)
            x1 = int(ex + ew + 2)
        else:
            # Right eye: top edge full width, bottom vertex at left (inner) edge
            x0 = int(ex - 2)
            x1 = int(ex + ew * (1.0 - frac))
        x0 = max(clip_x, x0)
        x1 = min(clip_x + clip_w, x1)
        if x1 > x0:
            gfx.fill_rect(x0, py, x1 - x0, 1, cr, cg, cb)


class ScreenPage(BasePage):
    title = "8. SCR"
    legend = "[L-Stick+A] Click/Drag  |  [R-Stick] Test Eye Pitch/Roll  |  [D-Pad] Adjust  |  [Y] Blink"

    EYE_SLIDERS = [
        ("Width",  "eyeW",  12, 48, 1, "{:.0f}px", (0, 229, 255)),
        ("Height", "eyeH",  12, 52, 1, "{:.0f}px", (0, 229, 255)),
        ("Radius", "eyeR",   0, 20, 1, "{:.0f}px", (0, 230, 118)),
        ("Dist",   "eyeSp",  4, 44, 1, "{:.0f}px", (255, 196, 0)),
    ]

    MOOD_DEFS = [
        (0, "NORM",  (0, 210, 245),  (10, 14, 22)),
        (1, "HAPPY", (0, 230, 118),  (10, 16, 24)),
        (2, "ANGRY", (255, 82, 82),  (255, 255, 255)),
        (3, "SLEEP", (180, 130, 255), (14, 14, 26)),
    ]

    def __init__(self):
        self.focus_idx = 0  # 0..3 eye sliders
        self._look_x = 0.0
        self._look_y = 0.0
        self._roll_tilt = 0.0
        self._sleep_open = 1.0
        self._blinking = False
        self._blink_start = 0.0
        self._next_blink = time.time() + 2.6
        self._last_t = time.time()

    def _trigger_blink(self, app=None):
        self._blinking = True
        self._blink_start = time.time()
        if app is not None:
            app.sound.play_tick(2)

    def _set_page(self, app, page_idx):
        app.robot.set_screen_param("page", page_idx, 0, 1, save=False)
        app.sound.play_tick(2 if page_idx == 1 else 1)
        app.show_toast("OLED Page: Animated EYE" if page_idx == 1 else "OLED Page: Robot STATUS")

    def _set_flip(self, app, flipped):
        app.robot.set_screen_param("flip", flipped, save=False)
        app.sound.play_tick(2 if flipped else 1)
        app.show_toast("OLED Rotation: FLIP 180° (Upside-Down)" if flipped else "OLED Rotation: NORMAL 0°")

    def _toggle_scanlines(self, app):
        with app.robot.lock:
            cur = bool(app.robot.screen.get("scanlines", True))
        nxt = not cur
        app.robot.set_screen_param("scanlines", nxt, save=False)
        app.sound.play_tick(2 if nxt else 1)
        app.show_toast("WALL-E EVE Scanlines: ON" if nxt else "WALL-E EVE Scanlines: OFF")

    def _set_mood(self, app, mood_idx):
        names = ("NORMAL", "HAPPY", "ANGRY", "SLEEP")
        app.robot.set_screen_param("mood", mood_idx, 0, 3, save=False)
        app.sound.play_tick(2)
        app.show_toast(f"Eye Emotion: {names[max(0, min(3, mood_idx))]}")

    def _reset_defaults(self, app):
        with app.robot.lock:
            app.robot.screen["eyeW"] = 28
            app.robot.screen["eyeH"] = 32
            app.robot.screen["eyeR"] = 8
            app.robot.screen["eyeSp"] = 16
            app.robot.screen["scanlines"] = True
            app.robot.screen["mood"] = 0
        app.robot.queue_screen_update(save=True)
        app.sound.play_tick(1)
        app.show_toast("Eye Settings Reset & Saved (EVE Normal, 28x32)")

    def _save_flash(self, app):
        app.robot.queue_screen_update(save=True)
        app.sound.play_bound()
        app.show_toast("OLED Screen & Eye Settings Saved to ESP32 Flash!")

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if app.just_pressed("Y"):
            self._trigger_blink(app)

        if dpad_ready and dy != 0:
            self.focus_idx = (self.focus_idx + dy) % len(self.EYE_SLIDERS)
            return True

        # Only use D-Pad Left/Right for sliders (keep Right Stick free to preview eye gaze!)
        dpad_x = -1 if app.buttons["LEFT"] else (1 if app.buttons["RIGHT"] else 0)
        if dpad_ready and dpad_x != 0:
            _, key, mn, mx, step, _, _ = self.EYE_SLIDERS[self.focus_idx]
            with app.robot.lock:
                cur = app.robot.screen.get(key, mn)
            app.robot.set_screen_param(key, cur + dpad_x * step, mn, mx, save=False)
            return True

        return False

    def _update_eye_preview(self, app, dt, is_sleepy):
        now = time.time()
        # Pitch UP (-ry > 0) -> eyes look UP (-Y); Pitch DOWN (-ry < 0) -> eyes look DOWN (+Y)
        pitch_cmd = -app.ry
        roll_cmd = app.rx
        tgt_y = -max(-1.0, min(1.0, pitch_cmd)) * 14.0
        tgt_x = max(-1.0, min(1.0, roll_cmd)) * 15.0
        tgt_tilt = max(-1.0, min(1.0, roll_cmd)) * 5.0

        alpha = min(1.0, 10.0 * dt)
        self._look_x += (tgt_x - self._look_x) * alpha
        self._look_y += (tgt_y - self._look_y) * alpha
        self._roll_tilt += (tgt_tilt - self._roll_tilt) * alpha

        tgt_open = 0.16 if is_sleepy else 1.0
        self._sleep_open += (tgt_open - self._sleep_open) * min(1.0, 8.0 * dt)

        blink_factor = 1.0
        if not is_sleepy:
            if not self._blinking and now >= self._next_blink:
                self._blinking = True
                self._blink_start = now
            if self._blinking:
                el = now - self._blink_start
                if el < 0.075:
                    blink_factor = 1.0 - el / 0.075
                elif el < 0.100:
                    blink_factor = 0.0
                elif el < 0.175:
                    blink_factor = (el - 0.100) / 0.075
                else:
                    self._blinking = False
                    blink_factor = 1.0
                    self._next_blink = now + random.uniform(2.4, 4.8)
        else:
            self._blinking = False
        return blink_factor

    def render(self, app, gfx):
        now = time.time()
        dt = max(0.005, min(0.06, now - self._last_t))
        self._last_t = now

        with app.robot.lock:
            scr = dict(app.robot.screen)
            rid = app.robot.robot_id or "D308"
            rip = app.robot.robot_ip or "192.168.1.42"
            mode = (app.robot.mode or "STAND").upper()
            disarming = bool(app.robot.disarming)
            hz = app.robot.loop_hz or 975
            ix, iy, iz = app.robot.init_x, app.robot.init_y, app.robot.init_z
            spd = app.robot.servo_speed

        page = int(scr.get("page", 0))
        flipped = bool(scr.get("flip", False))
        scanlines = bool(scr.get("scanlines", True))
        mood = max(0, min(3, int(scr.get("mood", 0))))
        eye_w = int(scr.get("eyeW", 28))
        eye_h = int(scr.get("eyeH", 32))
        eye_r = int(scr.get("eyeR", 8))
        eye_sp = int(scr.get("eyeSp", 16))

        auto_sleep = (mode == "SLEEP" or disarming)
        active_mood = 3 if auto_sleep else mood
        blink_f = self._update_eye_preview(app, dt, is_sleepy=(active_mood == 3))

        # ---------------------------------------------------------------------
        # LEFT COLUMN: 2x Pixel-Accurate Live 128x64 OLED Preview Panel
        # ---------------------------------------------------------------------
        vx, vy, vw, vh = 14, 70, 292, 330
        gfx.fill_rect(vx, vy, vw, vh, 14, 18, 30)
        gfx.draw_rect(vx, vy, vw, vh, 45, 58, 88)
        gfx.render_text(
            "ROBOT OLED LIVE PREVIEW (128x64)",
            vx + vw // 2, vy + 14, gfx.font_small, 0, 229, 255, align="center_both",
        )

        # SSD1306 PCB Bezel frame (268x152) containing exact 2x 256x128 OLED glass!
        bz_x = vx + (vw - 268) // 2
        bz_y = vy + 30
        gfx.fill_rect(bz_x, bz_y, 268, 152, 22, 34, 58)
        gfx.draw_rect(bz_x, bz_y, 268, 152, 70, 96, 140, thickness=2)
        for hx, hy in ((bz_x + 7, bz_y + 7), (bz_x + 260, bz_y + 7), (bz_x + 7, bz_y + 144), (bz_x + 260, bz_y + 144)):
            gfx.fill_circle(hx, hy, 3, 180, 155, 72)

        # Exact 256x128 black OLED active matrix (2x scale of 128x64!)
        ox = bz_x + 6
        oy = bz_y + 12
        ow, oh = 256, 128
        bg_col = (4, 7, 14)
        gfx.fill_rect(ox, oy, ow, oh, bg_col[0], bg_col[1], bg_col[2])
        gfx.draw_rect(ox - 1, oy - 1, ow + 2, oh + 2, 40, 56, 86)

        if page == 1:
            # Render exact 1:1 Eye geometry (2x scaled) matching ESP32 display_oled.cpp!
            cur_h = max(4, int(round(eye_h * self._sleep_open * blink_f)))
            eff_r = min(eye_r, eye_w // 2, cur_h // 2)
            total_w = 2 * eye_w + eye_sp
            max_sx = max(0, (128 - total_w) // 2 - 2)
            max_sy = max(0, (64 - eye_h) // 2 - 2)
            gx = max(-max_sx, min(max_sx, int(round(self._look_x))))
            gy = max(-max_sy, min(max_sy, int(round(self._look_y))))
            cx = 64 + gx
            cy = 32 + gy
            lx = max(1, min(127 - eye_w, cx - eye_sp // 2 - eye_w))
            rx_e = max(1, min(127 - eye_w, cx + (eye_sp + 1) // 2))
            tilt = int(round(self._roll_tilt))
            ly = max(1, min(63 - cur_h, cy - cur_h // 2 - tilt))
            ry_e = max(1, min(63 - cur_h, cy - cur_h // 2 + tilt))

            eye_col = (190, 242, 255)  # Classic ice-blue/white SSD1306 EVE glow!
            _fill_round_rect(gfx, ox + lx * 2, oy + ly * 2, eye_w * 2, cur_h * 2, eff_r * 2, eye_col)
            _fill_round_rect(gfx, ox + rx_e * 2, oy + ry_e * 2, eye_w * 2, cur_h * 2, eff_r * 2, eye_col)

            # Emotion Lid / Brow Masks (strictly clipped to 256x128 OLED glass)
            if cur_h >= 12:
                if active_mood == 1:  # HAPPY (WALL-E EVE joyful crescent smile!)
                    arc_r = max(eye_w // 2 + 2, int(eye_w * 0.65))
                    cut_off = int(cur_h * 0.46)
                    l_cx = ox + (lx + eye_w // 2) * 2
                    r_cx = ox + (rx_e + eye_w // 2) * 2
                    l_cy = oy + (ly + cut_off + arc_r) * 2
                    r_cy = oy + (ry_e + cut_off + arc_r) * 2
                    _fill_clipped_circle(gfx, l_cx, l_cy, arc_r * 2, ox, oy, ow, oh, bg_col)
                    _fill_clipped_circle(gfx, r_cx, r_cy, arc_r * 2, ox, oy, ow, oh, bg_col)
                    _fill_clipped_rect(gfx, ox + (lx - 1) * 2, l_cy, (eye_w + 2) * 2, cur_h * 2, ox, oy, ow, oh, bg_col)
                    _fill_clipped_rect(gfx, ox + (rx_e - 1) * 2, r_cy, (eye_w + 2) * 2, cur_h * 2, ox, oy, ow, oh, bg_col)
                elif active_mood == 2:  # ANGRY (Inward-slanted V-brow triangles!)
                    brow_drop = max(6, int(cur_h * 0.44))
                    _fill_angry_brow(
                        gfx, ox + lx * 2, oy + ly * 2, eye_w * 2, brow_drop * 2,
                        True, ox, oy, ow, oh, bg_col,
                    )
                    _fill_angry_brow(
                        gfx, ox + rx_e * 2, oy + ry_e * 2, eye_w * 2, brow_drop * 2,
                        False, ox, oy, ow, oh, bg_col,
                    )

            # Optional WALL-E EVE horizontal CRT scanlines!
            if scanlines:
                for sy in range(0, 64, 3):
                    gfx.fill_rect(ox, oy + sy * 2, ow, 2, bg_col[0], bg_col[1], bg_col[2])
        else:
            # Render miniature Status Page telemetry preview!
            col = (190, 242, 255)
            gfx.render_text(f"ID:{rid} {mode[:5]:<5} [ACT]", ox + 8, oy + 12, gfx.font_mono, col[0], col[1], col[2], align="left_mid")
            gfx.draw_line(ox + 4, oy + 22, ox + ow - 4, oy + 22, col[0], col[1], col[2])
            gfx.render_text(f"IP:{rip}", ox + 8, oy + 35, gfx.font_mono, col[0], col[1], col[2], align="left_mid")
            gfx.render_text(f"Loop:{hz:4.0f}Hz (0.4ms)", ox + 8, oy + 54, gfx.font_mono, col[0], col[1], col[2], align="left_mid")
            gfx.render_text("Mem:268KB | PS:2048K", ox + 8, oy + 73, gfx.font_mono, col[0], col[1], col[2], align="left_mid")
            gfx.render_text(f"Pose: X{ix:.0f} Y{iy:.0f} Z{iz:.0f}", ox + 8, oy + 92, gfx.font_mono, col[0], col[1], col[2], align="left_mid")
            gfx.render_text(f"Spd:{spd:3.0f}d/s [IDLE]", ox + 8, oy + 112, gfx.font_mono, col[0], col[1], col[2], align="left_mid")

        # Orientation & Emotion Telemetry Box below bezel
        iy0 = bz_y + 160
        gfx.fill_rect(vx + 12, iy0, vw - 24, 76, 10, 14, 24)
        gfx.draw_rect(vx + 12, iy0, vw - 24, 76, 38, 52, 82)
        mood_names = ("NORMAL", "HAPPY", "ANGRY", "SLEEP")
        mood_txt = "SLEEP (AUTO)" if auto_sleep else mood_names[active_mood]
        rot_txt = "FLIP 180°" if flipped else "NORMAL 0°"
        rot_col = (255, 196, 0) if flipped else (0, 230, 118)
        gfx.render_text(
            f"PAGE: {'2. EYE' if page == 1 else '1. STATUS'}  |  MOOD: {mood_txt}",
            vx + 20, iy0 + 16, gfx.font_small, 0, 229, 255, align="left_mid",
        )
        gfx.render_text(
            f"ROT: {rot_txt}  |  EVE SCAN: {'ON' if scanlines else 'OFF'}",
            vx + 20, iy0 + 38, gfx.font_small, rot_col[0], rot_col[1], rot_col[2], align="left_mid",
        )
        gfx.render_text(
            "Auto: SLEEP Pose->Sleep, STAND->Norm",
            vx + 20, iy0 + 59, gfx.font_small, 165, 188, 220, align="left_mid",
        )

        # Left Bottom Action Buttons: EVE SCANLINES Toggle + TEST BLINK
        btn_y = iy0 + 84
        btn_w = (vw - 24 - 8) // 2
        gfx.draw_interactive_button(
            vx + 12, btn_y, btn_w, 46,
            "EVE SCAN: ON" if scanlines else "EVE SCAN: OFF",
            active=scanlines, active_bg=(0, 210, 245), active_fg=(10, 14, 22), idle_bg=(28, 36, 56),
            font=gfx.font_small, on_click=lambda: self._toggle_scanlines(app),
        )
        gfx.draw_interactive_button(
            vx + 12 + btn_w + 8, btn_y, (vw - 24) - btn_w - 8, 46,
            "[Y] TEST BLINK",
            active=False, idle_bg=(32, 44, 72), font=gfx.font_small,
            on_click=lambda: self._trigger_blink(app),
        )

        # ---------------------------------------------------------------------
        # RIGHT COLUMN: Page, Flip, 4 Emotions, 4 Eye Sliders, Reset & Save
        # ---------------------------------------------------------------------
        rx = 314
        rw = SCREEN_W - 14 - rx
        half_w = (rw - 8) // 2

        # 1. Mutually Exclusive OLED Page Selector (Only 1 Active!)
        gfx.draw_interactive_button(
            rx, 70, half_w, 34, "1. STATUS PAGE",
            active=(page == 0), active_bg=(0, 210, 245), active_fg=(10, 14, 22), idle_bg=(24, 30, 46),
            font=gfx.font_small, on_click=lambda: self._set_page(app, 0),
        )
        gfx.draw_interactive_button(
            rx + half_w + 8, 70, rw - half_w - 8, 34, "2. EYE PAGE",
            active=(page == 1), active_bg=(0, 230, 118), active_fg=(10, 16, 24), idle_bg=(24, 30, 46),
            font=gfx.font_small, on_click=lambda: self._set_page(app, 1),
        )

        # 2. OLED Flip Orientation Toggle (Normal 0° vs Flip 180°)
        gfx.draw_interactive_button(
            rx, 109, half_w, 32, "OLED: NORMAL 0°",
            active=(not flipped), active_bg=(48, 126, 200), active_fg=(255, 255, 255), idle_bg=(24, 30, 46),
            font=gfx.font_small, on_click=lambda: self._set_flip(app, False),
        )
        gfx.draw_interactive_button(
            rx + half_w + 8, 109, rw - half_w - 8, 32, "OLED: FLIP 180°",
            active=flipped, active_bg=(255, 171, 0), active_fg=(14, 18, 28), idle_bg=(24, 30, 46),
            font=gfx.font_small, on_click=lambda: self._set_flip(app, True),
        )

        # 3. Eye Emotions Selector (NORM, HAPPY, ANGRY, SLEEP)
        gap = 6
        mw = (rw - 3 * gap) // 4
        for idx, (m_id, m_lbl, m_bg, m_fg) in enumerate(self.MOOD_DEFS):
            mx = rx + idx * (mw + gap)
            bw = mw if idx < 3 else (rx + rw - mx)
            gfx.draw_interactive_button(
                mx, 146, bw, 34, m_lbl,
                active=(active_mood == m_id), active_bg=m_bg, active_fg=m_fg, idle_bg=(24, 30, 46),
                font=gfx.font_small, on_click=lambda mid=m_id: self._set_mood(app, mid),
            )

        # 4. Four Live Eye Geometry Sliders (Width, Height, Corner Radius, Eye Distance)
        for idx, (lbl, key, mn, mx_v, _step, fmt, col) in enumerate(self.EYE_SLIDERS):
            ry = 186 + idx * 40
            focused = (self.focus_idx == idx)
            gfx.fill_rect(rx, ry, rw, 36, 24 if not focused else 30, 30 if not focused else 38, 46 if not focused else 58)
            bcol = (255, 214, 0) if focused else (48, 60, 90)
            gfx.draw_rect(rx, ry, rw, 36, bcol[0], bcol[1], bcol[2], thickness=(2 if focused else 1))
            gfx.draw_compact_slider(
                rx + 10, ry + 8, rw - 20, 20,
                lbl, float(scr.get(key, mn)), float(mn), float(mx_v), fmt,
                focused=focused, accent=col,
                on_change=lambda v, k=key, lo=mn, hi=mx_v: app.robot.set_screen_param(k, v, lo, hi, save=False),
                label_w=46, val_w=48,
            )

        # 5. Reset & Save to Flash Buttons
        by = 350
        bh = 400 - by
        gfx.draw_interactive_button(
            rx, by, 126, bh, "RESET EYES",
            active=False, idle_bg=(56, 36, 28), font=gfx.font_small,
            on_click=lambda: self._reset_defaults(app),
        )
        gfx.draw_interactive_button(
            rx + 134, by, rw - 134, bh, "SAVE TO FLASH",
            active=True, active_bg=(0, 230, 118), active_fg=(10, 16, 24), font=gfx.font_label,
            on_click=lambda: self._save_flash(app),
        )

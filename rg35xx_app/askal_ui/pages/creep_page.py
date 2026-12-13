"""Sub-tab CREEP inside 3. LEG: Interactive Gait Phase Composer (Overlap % + Manual Per-Leg Phase Sliders)."""

import time

from .base import BasePage
from ..constants import SCREEN_W
from ..preview_2d import draw_side_dog_animation, draw_creep_phase_diagram


LEG_COLORS = {
    0: (255, 196, 0),   # FL: Amber
    1: (6, 182, 212),   # FR: Cyan
    2: (56, 189, 248),  # RL: Sky Blue
    3: (236, 72, 153),  # RR: Pink
}


class CreepPage(BasePage):
    title = "CREEP"

    def __init__(self):
        self.focus_idx = 0   # 0=Overlap, 1=FR, 2=RL, 3=FL, 4=RR
        self.slow_mo = False
        self._anim_phase = 0.0
        self._ground_scroll = 0.0
        self._last_t = time.time()

    def _effective_starts(self, app):
        with app.robot.lock:
            ov = float(app.robot.creep_overlap)
            custom = bool(app.robot.creep_custom)
            phases = list(app.robot.creep_phases)
        if custom:
            return phases, ov, True
        d = 0.25 * (1.0 - max(0.0, min(100.0, ov)) / 100.0)
        return [0.50, 0.00, d, 0.50 + d], ov, False

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if app.just_pressed("Y"):
            self.slow_mo = not self.slow_mo
            app.sound.play_tick(2 if self.slow_mo else 1)
            app.show_toast("Preview Speed: SLOW-MO (0.3x)" if self.slow_mo else "Preview Speed: NORMAL (1.0x)")
            return False

        if dpad_ready and dy != 0:
            self.focus_idx = (self.focus_idx + dy) % 5
            return True

        if dpad_ready and dx != 0:
            if self.focus_idx == 0:
                with app.robot.lock:
                    cur_ov = float(app.robot.creep_overlap)
                app.robot.set_creep_overlap(cur_ov + dx * 5.0)
            else:
                # 1=FR(1), 2=RL(2), 3=FL(0), 4=RR(3)
                leg_map = {1: 1, 2: 2, 3: 0, 4: 3}
                leg_idx = leg_map[self.focus_idx]
                starts, _, _ = self._effective_starts(app)
                nxt = (starts[leg_idx] + dx * 0.02) % 1.0
                app.robot.set_creep_leg_phase(leg_idx, nxt)
            return True
        return False

    def _apply_preset(self, app, label, ov, custom, phases):
        app.robot.apply_creep_preset(ov, custom, phases)
        app.sound.play_tick(2)
        app.show_toast(f"CREEP Preset: {label}")

    def _test_creep_live(self, app):
        with app.robot.lock:
            armed = app.robot.armed
        if not armed:
            app.sound.play_error()
            app.show_toast("Robot DISARMED — ARM on [1. MAIN] first to test live!")
            return
        app.robot.set_mode_async("WALK")
        app.sound.play_tick(2)
        app.show_toast("Active Gait -> L2: CREEP (Drive on 1. MAIN to feel it!)")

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
            air_ms = app.robot.swing_time_ms

        starts, ov_pct, is_custom = self._effective_starts(app)

        speed_factor = max(0.25, min(2.5, stance_spd / 300.0))
        cycle_hz = 0.95 * speed_factor
        air_s = max(0.095, min(0.45, air_ms / 1000.0))
        max_cycle = 0.34 / air_s
        if cycle_hz > max_cycle:
            cycle_hz = max_cycle
        eff_duty = max(0.14, min(0.34, air_s * cycle_hz))

        time_mult = 0.30 if self.slow_mo else 1.0
        self._anim_phase = (self._anim_phase + cycle_hz * dt * time_mult) % 1.0
        self._ground_scroll += sl * cycle_hz * 1.1 * dt * time_mult

        # ---------------------------------------------------------------------
        # LEFT COLUMN: Live Color-Coded 4-Bar Animation + 4-Leg Phase Diagram
        # ---------------------------------------------------------------------
        vx, vw = 14, 292
        top_h = 160
        draw_side_dog_animation(
            gfx,
            vx, top_y, vw, top_h,
            p=p,
            ix=ix, iy=iy, iz=iz,
            step_h=sh, stride_l=sl,
            swing_curve=curve,
            gait_phase=self._anim_phase,
            swing_duty=eff_duty,
            title="CREEP GAIT LIVE PREVIEW" + (" (0.3x)" if self.slow_mo else ""),
            ground_scroll_mm=self._ground_scroll,
            highlight_swing=True,
            show_arch=True,
            leg_starts=starts,
            leg_colors=LEG_COLORS,
        )
        # Compact color legend along bottom of animation box
        ly_leg = top_y + top_h - 9
        gfx.render_text("FR", vx + 38, ly_leg, gfx.font_small, 6, 182, 212, align="center_both")
        gfx.render_text("RL", vx + 98, ly_leg, gfx.font_small, 56, 189, 248, align="center_both")
        gfx.render_text("FL", vx + 162, ly_leg, gfx.font_small, 255, 196, 0, align="center_both")
        gfx.render_text("RR", vx + 224, ly_leg, gfx.font_small, 236, 72, 153, align="center_both")

        draw_creep_phase_diagram(
            gfx, vx, top_y + top_h + 6, vw, 400 - (top_y + top_h + 6),
            gait_phase=self._anim_phase,
            swing_duty=eff_duty,
            leg_starts=starts,
            air_ms=air_ms,
            cycle_hz=cycle_hz,
            on_drag_leg=lambda leg_id, p_val: app.robot.set_creep_leg_phase(leg_id, p_val),
        )

        # ---------------------------------------------------------------------
        # RIGHT COLUMN: Overlap/Manual Toggle, Overlap %, 4 Leg Phase Sliders, Presets, Save
        # ---------------------------------------------------------------------
        rx = 314
        rw = SCREEN_W - 14 - rx

        # Row 1 (y=98..128): Mode Toggle (AUTO OVERLAP <-> MANUAL PHASES) + Slow-Mo Toggle
        mode_w = 196
        gfx.draw_interactive_button(
            rx, top_y, mode_w, 30,
            "MODE: MANUAL PHASES" if is_custom else "MODE: AUTO OVERLAP",
            active=True,
            active_bg=(217, 70, 239) if is_custom else (0, 210, 245),
            active_fg=(255, 255, 255) if is_custom else (10, 14, 22),
            font=gfx.font_small,
            on_click=lambda: (
                app.robot.set_creep_custom(not is_custom),
                app.sound.play_tick(2 if not is_custom else 1),
            ),
        )
        gfx.draw_interactive_button(
            rx + mode_w + 8, top_y, rw - mode_w - 8, 30,
            "[Y] SLOW 0.3x" if self.slow_mo else "[Y] 1.0x SPD",
            active=self.slow_mo,
            active_bg=(255, 171, 0), active_fg=(14, 18, 28), idle_bg=(24, 30, 46),
            font=gfx.font_small,
            on_click=lambda: (setattr(self, "slow_mo", not self.slow_mo), app.sound.play_tick(2 if self.slow_mo else 1)),
        )

        # Row 2 (y=133..167): Overlap % Slider (auto-computes FR/RL/FL/RR!)
        ov_y = top_y + 35
        ov_foc = (self.focus_idx == 0)
        gfx.fill_rect(rx, ov_y, rw, 34, 24 if not ov_foc else 30, 30 if not ov_foc else 38, 46 if not ov_foc else 58)
        bcol = (255, 214, 0) if ov_foc else ((0, 210, 245) if not is_custom else (48, 60, 90))
        gfx.draw_rect(rx, ov_y, rw, 34, bcol[0], bcol[1], bcol[2], thickness=(2 if ov_foc else 1))
        gfx.draw_compact_slider(
            rx + 10, ov_y + 7, rw - 20, 20,
            "Overlap", ov_pct, 0.0, 100.0, "{:.0f}%",
            focused=ov_foc, accent=(0, 229, 255),
            on_change=lambda v: app.robot.set_creep_overlap(v),
            label_w=48, val_w=46,
        )

        # Rows 3..6 (y=172..312): 4 Manual Per-Leg Phase Sliders (FR, RL, FL, RR in 0..99%)
        leg_rows = [
            (1, "FR Ph", 1, (6, 182, 212)),
            (2, "RL Ph", 2, (56, 189, 248)),
            (3, "FL Ph", 0, (255, 196, 0)),
            (4, "RR Ph", 3, (236, 72, 153)),
        ]
        for f_idx, lbl, leg_id, col in leg_rows:
            ry = top_y + 74 + (f_idx - 1) * 36
            foc = (self.focus_idx == f_idx)
            gfx.fill_rect(rx, ry, rw, 32, 22 if not foc else 30, 28 if not foc else 38, 44 if not foc else 58)
            bc = (255, 214, 0) if foc else (48, 60, 90)
            gfx.draw_rect(rx, ry, rw, 32, bc[0], bc[1], bc[2], thickness=(2 if foc else 1))
            gfx.draw_compact_slider(
                rx + 10, ry + 6, rw - 20, 20,
                lbl, starts[leg_id] * 100.0, 0.0, 99.0, "{:.0f}%",
                focused=foc, accent=col,
                on_change=lambda v, lid=leg_id: app.robot.set_creep_leg_phase(lid, v / 100.0),
                label_w=48, val_w=46,
            )

        # Row 7 (y=318..348): 4 One-Tap Gait Presets (CRAWL, BITTLE, TROT, PACE)
        py = top_y + 220
        gap = 6
        pw = (rw - 3 * gap) // 4
        presets = [
            ("CRAWL",  0.0,   False, [0.50, 0.00, 0.25, 0.75]),
            ("BITTLE", 25.0,  False, [0.50, 0.00, 0.19, 0.69]),
            ("TROT",   100.0, False, [0.50, 0.00, 0.00, 0.50]),
            ("PACE",   0.0,   True,  [0.50, 0.00, 0.50, 0.00]),
        ]
        for idx, (plbl, pov, pcust, pph) in enumerate(presets):
            bx = rx + idx * (pw + gap)
            bw = pw if idx < 3 else (rx + rw - bx)
            is_act = (not is_custom and not pcust and abs(ov_pct - pov) < 2.0) or (
                is_custom and pcust and all(abs(starts[k] - pph[k]) < 0.03 for k in range(4))
            )
            gfx.draw_interactive_button(
                bx, py, bw, 30, plbl,
                active=is_act, active_bg=(0, 210, 245), active_fg=(10, 14, 22), idle_bg=(24, 30, 46),
                font=gfx.font_small,
                on_click=lambda l=plbl, o=pov, c=pcust, ph=pph: self._apply_preset(app, l, o, c, ph),
            )

        # Row 8 (y=354..400): TEST CREEP + SAVE TO FLASH
        by = top_y + 256
        bh = 400 - by
        gfx.draw_interactive_button(
            rx, by, 118, bh, "USE CREEP",
            active=False, idle_bg=(36, 52, 82), font=gfx.font_small,
            on_click=lambda: self._test_creep_live(app),
        )
        gfx.draw_interactive_button(
            rx + 126, by, rw - 126, bh, "SAVE TO FLASH",
            active=True, active_bg=(0, 230, 118), active_fg=(10, 16, 24), font=gfx.font_label,
            on_click=lambda: (
                app.robot.queue_pose_update(save=True),
                app.sound.play_bound(),
                app.show_toast("CREEP Overlap & Custom Leg Phases Saved to Flash!"),
            ),
        )

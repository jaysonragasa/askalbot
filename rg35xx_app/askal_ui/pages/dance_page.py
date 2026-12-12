"""Page 8: 3D DANCE STUDIO + LIVE PHYSICAL ROBOT PREVIEW & KEYFRAME SEQUENCER."""

import time
import math

from .base import BasePage
from .idle_subpage import IdleSubPage
from ..constants import SCREEN_W
from askal_sim.sim_robot import SimRobot
from askal_sim.world3d import World3D
from askal_sim.renderer3d import Renderer3D, CAM_ORBIT
from askal_sim.dance_sequencer import DanceSequencer


class DancePage(BasePage):
    title = "6. DANCE"
    allows_robot_control = True  # Streams live pose/paws or IDLE pet life when PHYSICAL LIVE is ON
    enable_virtual_mouse = True  # Virtual mouse cursor enabled for clicking tabs & buttons!
    legend = "D-PAD:LEAN/HT F+LR:DUR | R-STK:TILT | L3:CENTER F+L3:LIVE | A:CAP Y:PLAY"

    def __init__(self):
        self.sub_idx = 0  # 0 = DANCE STUDIO, 1 = IDLE (PET LIFE)
        self.idle_sub = IdleSubPage()

        self.world = World3D()
        self.sim_robot = SimRobot(preset_idx=1)  # Starts MG90S Mini w/ BTM-CTR COG, auto-syncs to real bot!
        self.sim_robot.set_dance_mode(True)
        self.renderer = None
        self.sequencer = DanceSequencer()

        # Safety default: ALWAYS starts in 3D SIM ONLY until user presses L3 or clicks PHYSICAL LIVE!
        self.physical_live = False
        self.lstick_lean_mode = False

        # Live manual posing state (held lean_x/lean_y when dragging in 3D viewport!)
        self.lean_x = 0.0
        self.lean_y = 0.0
        self.z_off = 0.0
        self.yaw = 0.0
        self.lifts = [0.0, 0.0, 0.0, 0.0]
        self.foot_x = [0.0, 0.0, 0.0, 0.0]
        self.foot_y = [0.0, 0.0, 0.0, 0.0]

        # Hold timers
        self._r3_hold_start = None
        self._r3_auto_fired = False
        self._b_hold_start = None
        self._b_clear_fired = False
        self._last_t = time.time()

    def _ensure_renderer(self, gfx):
        if self.renderer is None:
            self.renderer = Renderer3D(gfx)
            self.renderer.set_viewport(15, 71, 344, 264)
            self.renderer.cam.mode = CAM_ORBIT
            self.renderer.cam.orbit_yaw = 2.48
            self.renderer.cam.orbit_pitch = 0.34
            self.renderer.cam.zoom = 1.05
            self.renderer.cam.snap_to(self.sim_robot)

    def _sync_sim_geometry_from_real(self, app):
        """Mirror the connected physical robot's exact linkage & stand dimensions into the 3D preview."""
        with app.robot.lock:
            lnk = dict(app.robot.linkage)
            ix, iy, iz = app.robot.init_x, app.robot.init_y, app.robot.init_z

        cfg = self.sim_robot.cfg
        cfg["bodyL"] = lnk.get("bodyL", cfg["bodyL"])
        cfg["bodyW"] = lnk.get("bodyW", cfg["bodyW"])
        cfg["coxa"] = lnk.get("coxa", cfg["coxa"])
        cfg["femur"] = lnk.get("femur", cfg["femur"])
        cfg["tibia"] = lnk.get("tibia", cfg["tibia"])
        cfg["horn"] = lnk.get("horn", cfg["horn"])
        cfg["rod"] = lnk.get("rod", cfg["rod"])
        cfg["cowbell"] = lnk.get("cowbell", cfg["cowbell"])
        cfg["s2x"] = lnk.get("s2x", cfg["s2x"])
        cfg["s2y"] = lnk.get("s2y", cfg["s2y"])
        cfg["name"] = "MG90S" if cfg["bodyL"] < 195.0 else "MG996R"
        cfg["bodyH"] = 42.0 if cfg["bodyL"] < 195.0 else 56.0
        self.sim_robot.init_x = ix
        self.sim_robot.init_y = iy
        self.sim_robot.init_z = iz

    def _switch_sub(self, app, new_idx):
        if new_idx == self.sub_idx:
            return
        self.on_leave(app)
        self.sub_idx = new_idx
        app.sound.play_tick(2 if new_idx == 1 else 1)

    def on_leave(self, app):
        """Safety lock: disable physical mirror & zero any raised paws when leaving tab or E-Stopping."""
        self.physical_live = False
        self.sequencer.playing = False
        self.idle_sub.on_leave(app)
        app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)

    def _toggle_physical_live(self, app):
        if self.physical_live:
            self.physical_live = False
            app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)
            app.sound.play_tick(0)
            app.show_toast("PHYSICAL LIVE: OFF (3D Preview Only — Robot Neutral)")
            return

        # Safety check: require at least one bound & armed robot before enabling live physical mirror!
        bound_bots = app.robot.get_bound_robots()
        with app.robot.lock:
            target = app.robot.control_target
            any_armed = any(
                b["armed"] for b in bound_bots
                if target == "ALL" or b["id"] == target
            ) or app.robot.armed

        if not bound_bots or not any_armed:
            app.sound.play_error()
            app.show_toast("ARM ROBOT FIRST ON [1. MAIN] BEFORE PHYSICAL PREVIEW!", 2.2)
            return

        # Make sure the physical robot is in STAND mode ready to mirror poses & paw lifts!
        with app.robot.lock:
            cur_mode = app.robot.mode
        if cur_mode != "STAND":
            app.robot.set_mode_async("STAND")

        self.physical_live = True
        app.sound.play_armed()
        app.show_toast("PHYSICAL LIVE: ON — Sticks & L1/R1/L2/R2 Move Real Robot!", 2.2)

    def _center_pose(self, app):
        self.sequencer.playing = False
        self.lean_x = 0.0
        self.lean_y = 0.0
        self.z_off = 0.0
        self.yaw = 0.0
        self.lifts = [0.0, 0.0, 0.0, 0.0]
        self.foot_x = [0.0, 0.0, 0.0, 0.0]
        self.foot_y = [0.0, 0.0, 0.0, 0.0]
        app.sound.play_tick(1)
        app.show_toast("POSE CENTERED TO NEUTRAL")

    def _cycle_preset_step(self, app, delta):
        pname = self.sequencer.cycle_preset(delta)
        app.sound.play_tick(2 if delta > 0 else 1)
        app.show_toast(f"PRESET STEP: {pname}", 1.4)

    def _add_preset_step(self, app):
        added, pname = self.sequencer.append_preset_step()
        if added > 0:
            app.sound.play_bound()
            app.show_toast(f"ADDED {pname} (+{added} keys -> {len(self.sequencer.frames)} total)", 1.9)
        else:
            app.sound.play_error()
            app.show_toast("SLOT FULL (MAX 32 KEYFRAMES)")

    def _toggle_paw(self, app, leg_i, leg_lbl):
        self.sequencer.playing = False
        lift_h = 46.0 if self.sim_robot.cfg["bodyL"] < 195.0 else 56.0
        self.lifts[leg_i] = 0.0 if self.lifts[leg_i] > 6.0 else lift_h
        app.sound.play_tick(3 if self.lifts[leg_i] > 6.0 else 0)
        live_tag = " [LIVE!]" if self.physical_live else " [SIM]"
        app.show_toast(f"PAW {leg_lbl}: {'RAISED' if self.lifts[leg_i] > 6.0 else 'PLANTED'}{live_tag}", 1.2)

    def _capture_keyframe(self, app):
        self.sequencer.playing = False
        dp = self.sim_robot.dance_pose
        ok = self.sequencer.capture(
            pitch=dp.get("pitch", 0.0),
            roll=dp.get("roll", 0.0),
            yaw=dp.get("yaw", 0.0),
            shift_x=dp.get("shift_x", 0.0),
            shift_y=dp.get("shift_y", 0.0),
            z_off=dp.get("z_off", 0.0),
            lifts=dp.get("lifts", [0.0, 0.0, 0.0, 0.0]),
            foot_x=dp.get("foot_x", [0.0, 0.0, 0.0, 0.0]),
            foot_y=dp.get("foot_y", [0.0, 0.0, 0.0, 0.0]),
        )
        if ok:
            app.sound.play_bound()
            app.show_toast(f"SAVED KEY #{len(self.sequencer.frames)} ({self.sequencer.step_duration_ms}ms)")
        else:
            app.sound.play_error()
            app.show_toast("SLOT FULL (MAX 32 KEYFRAMES)")

    def _toggle_play(self, app):
        if len(self.sequencer.frames) < 2:
            app.sound.play_error()
            app.show_toast("RECORD AT LEAST 2 KEYFRAMES TO PLAY!")
            return
        is_pl = self.sequencer.toggle_play()
        app.sound.play_armed() if is_pl else app.sound.play_tick(0)
        mode_tag = "ON REAL ROBOT!" if self.physical_live else "(3D Preview)"
        app.show_toast(f"PLAYING {self.sequencer.slot_name} {mode_tag}" if is_pl else "PAUSED DANCE")

    def _delete_last_key(self, app):
        if self.sequencer.delete_last():
            app.sound.play_unbound()
            app.show_toast(f"DELETED LAST KEY ({len(self.sequencer.frames)} left)")
        else:
            app.sound.play_error()

    def _cycle_slot(self, app):
        sname = self.sequencer.cycle_slot()
        app.sound.play_tick(2)
        app.show_toast(f"DANCE SLOT: {sname} ({len(self.sequencer.frames)} keys)")

    def _load_keyframe_preview(self, app, idx):
        if 0 <= idx < len(self.sequencer.frames):
            self.sequencer.playing = False
            self.sequencer.cur_idx = idx
            fr = self.sequencer.frames[idx]
            self.lean_x = fr["shift_x"]
            self.lean_y = fr["shift_y"]
            self.z_off = fr["z_off"]
            self.yaw = fr.get("yaw", 0.0)
            self.lifts = list(fr["lifts"])
            self.foot_x = list(fr.get("foot_x", [0.0, 0.0, 0.0, 0.0]))
            self.foot_y = list(fr.get("foot_y", [0.0, 0.0, 0.0, 0.0]))
            self.sim_robot.dance_pose = dict(fr)
            app.sound.play_tick(2)
            tag_s = f" [{fr['tag']}]" if fr.get("tag") else ""
            app.show_toast(f"LOADED KEY #{idx + 1}{tag_s} ({fr['duration_ms']}ms)")

    def _drag_3d_lean(self, mx, my, vx, vy, vw, vh):
        self.sequencer.playing = False
        nx = ((mx - (vx + vw * 0.5)) / max(1.0, vw * 0.42))
        ny = ((my - (vy + vh * 0.5)) / max(1.0, vh * 0.42))
        nx = max(-1.0, min(1.0, nx))
        ny = max(-1.0, min(1.0, ny))
        self.lean_x = round(-ny * 26.0, 1)
        self.lean_y = round(-nx * 24.0, 1)

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if self.sub_idx == 1:
            return self.idle_sub.handle_input(app, dt, dpad_ready, dx, dy)
        now = time.time()

        # L3 = Instant Center Pose | F + L3 = Toggle PHYSICAL LIVE PREVIEW!
        if app.just_pressed("L3"):
            if app.buttons["F"]:
                self._toggle_physical_live(app)
            else:
                self._center_pose(app)

        # R3 tap = Cycle COG Battery Mount; Hold 0.55s = Toggle AUTO-COG Balance
        if app.just_pressed("R3"):
            self._r3_hold_start = now
            self._r3_auto_fired = False
        if app.buttons["R3"] and self._r3_hold_start is not None:
            if not self._r3_auto_fired and (now - self._r3_hold_start) >= 0.55:
                self._r3_auto_fired = True
                en = self.sim_robot.toggle_auto_cog()
                app.sound.play_bound() if en else app.sound.play_tick(0)
                app.show_toast(f"AUTO-COG BALANCE: {'ON' if en else 'OFF (Manual Balance)'}")
        if not app.buttons["R3"] and self._r3_hold_start is not None:
            if not self._r3_auto_fired:
                mnt = self.sim_robot.cycle_cog_mount()
                app.sound.play_tick(2)
                app.show_toast(f"COG MOUNT: {mnt['label']}")
            self._r3_hold_start = None
            self._r3_auto_fired = False

        # L1/R1/L2/R2 = Toggle Individual Paw Lifts (FL, FR, RL, RR)!
        paw_map = [("L1", 0, "FL"), ("R1", 1, "FR"), ("L2", 2, "RL"), ("R2", 3, "RR")]
        for btn_name, leg_i, leg_lbl in paw_map:
            if app.just_pressed(btn_name):
                self._toggle_paw(app, leg_i, leg_lbl)

        # D-Pad: Up/Down = Rise/Squat | Left/Right = Lean Left/Right | F + Left/Right = Keyframe Duration
        if app.buttons["F"]:
            if dpad_ready and dx != 0:
                ms = self.sequencer.adjust_duration(dx * 50)
                app.sound.play_tick(2 if dx > 0 else 1)
                app.show_toast(f"KEYFRAME DURATION: {ms} ms")
                return True
        else:
            if app.buttons["UP"]:
                self.sequencer.playing = False
                self.z_off = max(-22.0, self.z_off - 38.0 * dt)
            if app.buttons["DOWN"]:
                self.sequencer.playing = False
                self.z_off = min(32.0, self.z_off + 38.0 * dt)
            if app.buttons["LEFT"]:
                self.sequencer.playing = False
                self.lean_y = min(26.0, self.lean_y + 42.0 * dt)
            if app.buttons["RIGHT"]:
                self.sequencer.playing = False
                self.lean_y = max(-26.0, self.lean_y - 42.0 * dt)

        # A = Capture keyframe ONLY if mouse did NOT click a UI button/tab!
        if app.just_pressed("A") and not getattr(app, "mouse_clicked_hotspot", False):
            self._capture_keyframe(app)

        # Y = Play / Pause Dance Sequence Loop!
        if app.just_pressed("Y"):
            self._toggle_play(app)

        # B tap = Delete Last Keyframe; Hold 0.8s = Clear Slot
        if app.just_pressed("B"):
            self._b_hold_start = now
            self._b_clear_fired = False
        if app.buttons["B"] and self._b_hold_start is not None:
            if not self._b_clear_fired and (now - self._b_hold_start) >= 0.8:
                self._b_clear_fired = True
                self.sequencer.clear_slot()
                app.sound.play_disarmed()
                app.show_toast(f"CLEARED SLOT: {self.sequencer.slot_name}")
        if not app.buttons["B"] and self._b_hold_start is not None:
            if not self._b_clear_fired:
                self._delete_last_key(app)
            self._b_hold_start = None
            self._b_clear_fired = False

        # START = Cycle Dance Slots
        if app.just_pressed("START") and not app.buttons["F"]:
            self._cycle_slot(app)

        # Update active pose (either smooth keyframe playback OR live joystick + paw buttons!)
        if self.sequencer.playing:
            pose_frame = self.sequencer.step_playback(dt)
            if pose_frame is not None:
                self.sim_robot.dance_pose = pose_frame
        else:
            sx = (-app.ly * 26.0) if self.lstick_lean_mode else self.lean_x
            sy = (-app.lx * 24.0) if self.lstick_lean_mode else self.lean_y
            self.sim_robot.dance_pose = {
                "pitch": -app.ry * 15.0,          # R-Stick ALWAYS controls live Pitch & Roll!
                "roll": app.rx * 15.0,
                "yaw": self.yaw,
                "shift_x": sx,
                "shift_y": sy,
                "z_off": self.z_off,
                "lifts": list(self.lifts),
                "foot_x": list(self.foot_x),
                "foot_y": list(self.foot_y),
            }

        # Step 3D preview physics & COG stability!
        self._sync_sim_geometry_from_real(app)
        self.sim_robot.update(dt, self.world)

        # Stream LIVE pose + 3D foot slides + paw lifts + AUTO-COG shift directly to physical robot if LIVE is ON!
        if self.physical_live:
            with app.robot.lock:
                still_armed = app.robot.armed
            if not still_armed:
                self.physical_live = False
                app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)
                app.show_toast("ROBOT DISARMED — PHYSICAL LIVE TURNED OFF")
            else:
                dp = self.sim_robot.dance_pose
                # Include AUTO-COG balance shift if enabled so the real robot shifts weight too!
                sx_send = dp.get("shift_x", 0.0) + (self.sim_robot.auto_shift_x if self.sim_robot.auto_cog_balance else 0.0)
                sy_send = dp.get("shift_y", 0.0) + (self.sim_robot.auto_shift_y if self.sim_robot.auto_cog_balance else 0.0)
                app.robot.set_control(
                    fwd=0.0,
                    turn=0.0,
                    strafe=0.0,
                    pitch=max(-1.0, min(1.0, dp.get("pitch", 0.0) / 15.0)),
                    roll=max(-1.0, min(1.0, dp.get("roll", 0.0) / 15.0)),
                    step=0,
                    sx=sx_send,
                    sy=sy_send,
                    sz=dp.get("z_off", 0.0),
                    lifts=dp.get("lifts", (0.0, 0.0, 0.0, 0.0)),
                    yaw=dp.get("yaw", 0.0),
                    foot_x=dp.get("foot_x", (0.0, 0.0, 0.0, 0.0)),
                    foot_y=dp.get("foot_y", (0.0, 0.0, 0.0, 0.0)),
                )
        else:
            app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)

        return False

    def render(self, app, gfx):
        # Sub-tab bar (y = 68..90): DANCE STUDIO | IDLE (PET LIFE)
        bar_x, bar_y, bar_w, bar_h = 14, 68, SCREEN_W - 28, 22
        tab_w = (bar_w - 6) // 2
        for i, title in enumerate(("DANCE STUDIO  (Keyframe Recorder)", "IDLE  (Autonomous Pet Life)")):
            tx = bar_x + i * (tab_w + 6)
            gfx.draw_interactive_button(
                tx, bar_y, tab_w, bar_h, title,
                active=(self.sub_idx == i),
                active_bg=(213, 0, 249) if i == 0 else (0, 210, 245),
                active_fg=(255, 255, 255) if i == 0 else (10, 14, 22),
                idle_bg=(22, 28, 44),
                font=gfx.font_small,
                on_click=lambda idx=i: self._switch_sub(app, idx),
            )

        if self.sub_idx == 1:
            self.idle_sub.render(app, gfx, top_y=96)
            return

        self._ensure_renderer(gfx)

        now = time.time()
        dt = max(0.005, min(0.05, now - self._last_t))
        self._last_t = now
        self.renderer.cam.update(dt, self.sim_robot)

        # ---------------------------------------------------------------------
        # 1. LEFT PANEL: Live 3D AskalBot & COG Viewport (14, 96, 346, 242)
        # ---------------------------------------------------------------------
        top_y = 96
        vx, vy, vw, vh = 14, top_y, 346, 242
        self.renderer.set_viewport(vx + 1, vy + 1, vw - 2, vh - 2)
        self.renderer.render_scene(self.sim_robot, self.world, simple_studio=True)

        border_col = (255, 110, 48) if self.physical_live else (0, 229, 255)
        gfx.draw_rect(vx, vy, vw, vh, border_col[0], border_col[1], border_col[2], thickness=2)

        # Translucent COG & Stability HUD badge inside top of 3D viewport
        gfx.fill_rect(vx + 6, vy + 6, vw - 12, 22, 10, 14, 24, 195)
        cog_name = self.sim_robot.cog_mount["name"]
        auto_tag = "AUTO" if self.sim_robot.auto_cog_balance else "MAN"
        m_mm = int(round(self.sim_robot.cog_margin_mm))
        if not self.sim_robot.cog_stable and m_mm < 0:
            stab_txt, stab_col = f"TIPPING! ({m_mm}mm)", (255, 82, 82)
        elif m_mm < 12:
            stab_txt, stab_col = f"EDGE (+{max(0, m_mm)}mm)", (255, 196, 0)
        else:
            stab_txt, stab_col = f"STABLE (+{m_mm}mm)", (0, 230, 118)

        gfx.render_text(
            f"COG: {cog_name} ({auto_tag})",
            vx + 12, vy + 17, gfx.font_small, 255, 214, 0, align="left_mid",
        )
        gfx.render_text(
            stab_txt,
            vx + vw - 12, vy + 17, gfx.font_small, stab_col[0], stab_col[1], stab_col[2], align="right_mid",
        )

        # Bottom corner bot size label + clickable Reset Lean pill inside viewport
        gfx.fill_rect(vx + 6, vy + vh - 24, 152, 18, 10, 14, 24, 185)
        gfx.render_text(
            f"3D ({self.sim_robot.cfg['name']}) Drag:Lean",
            vx + 12, vy + vh - 15, gfx.font_small, 175, 200, 232, align="left_mid",
        )
        # Register 3D viewport drag hotspot so holding [A] + moving cursor drags Body Lean X/Y!
        gfx.register_hotspot(
            vx + 2, vy + 30, vw - 4, vh - 58,
            on_click=lambda: self._drag_3d_lean(gfx.mouse_x, gfx.mouse_y, vx, vy, vw, vh),
            on_drag=lambda mx, my: self._drag_3d_lean(mx, my, vx, vy, vw, vh),
        )
        # Clickable COG header bar inside viewport -> cycles COG battery mount!
        gfx.register_hotspot(
            vx + 6, vy + 6, vw - 12, 22,
            on_click=lambda: (
                app.sound.play_tick(2),
                app.show_toast(f"COG MOUNT: {self.sim_robot.cycle_cog_mount()['label']}"),
            ),
        )
        # Clickable ZERO LEAN mini button at bottom-right of 3D viewport
        zrx, zry, zrw, zrh = vx + vw - 80, vy + vh - 24, 74, 18
        gfx.fill_rect(zrx, zry, zrw, zrh, 26, 36, 56, 215)
        gfx.draw_rect(zrx, zry, zrw, zrh, 74, 96, 138)
        gfx.render_text("[L3] CTR", zrx + zrw // 2, zry + zrh // 2, gfx.font_small, 200, 220, 245, align="center_both")
        gfx.register_hotspot(
            zrx, zry, zrw, zrh,
            on_click=lambda: self._center_pose(app),
        )

        # ---------------------------------------------------------------------
        # 2. RIGHT PANEL: Clickable Physical Live Toggle + Paw Lifts + Actions
        # ---------------------------------------------------------------------
        rx = 368
        rw = SCREEN_W - 14 - rx  # 258 px

        # Prominent Clickable [F+L3] PHYSICAL LIVE Toggle Card (h=36)
        live_hov = gfx.mouse_enabled and gfx.point_in_rect(gfx.mouse_x, gfx.mouse_y, (rx, top_y, rw, 36))
        if self.physical_live:
            pulse = int(30 * abs(math.sin(now * 5.0)))
            gfx.fill_rect(rx, top_y, rw, 36, min(255, 195 + pulse), 48, 36)
            gfx.draw_rect(rx, top_y, rw, 36, 255, 214, 0, thickness=2)
            gfx.render_text("[F+L3] PHYSICAL LIVE: ON!", rx + rw // 2, top_y + 12, gfx.font_btn, 255, 255, 255, align="center_both")
            gfx.render_text("Real robot mirrors dance & slides", rx + rw // 2, top_y + 27, gfx.font_small, 255, 235, 190, align="center_both")
        else:
            gfx.fill_rect(rx, top_y, rw, 36, 32 if live_hov else 22, 46 if live_hov else 32, 72 if live_hov else 52)
            bd = (255, 214, 0) if live_hov else (0, 229, 255)
            gfx.draw_rect(rx, top_y, rw, 36, bd[0], bd[1], bd[2], thickness=2)
            gfx.render_text("[F+L3] PHYSICAL LIVE: OFF", rx + rw // 2, top_y + 12, gfx.font_btn, 0, 229, 255, align="center_both")
            gfx.render_text("Click or F+L3 to test on real bot", rx + rw // 2, top_y + 27, gfx.font_small, 170, 192, 220, align="center_both")
        gfx.register_hotspot(rx, top_y, rw, 36, on_click=lambda: self._toggle_physical_live(app))

        # 4 Clickable Individual Paw Lift Cards (L1:FL, R1:FR, L2:RL, R2:RR) (h=34)
        paw_y = top_y + 40
        paw_specs = [("L1", "FL", 0), ("R1", "FR", 1), ("L2", "RL", 2), ("R2", "RR", 3)]
        pw = (rw - 12) // 4
        lifts = self.sim_robot.dance_pose.get("lifts", [0.0, 0.0, 0.0, 0.0])
        for i, (btn_lbl, leg_lbl, idx) in enumerate(paw_specs):
            px = rx + i * (pw + 4)
            raised = lifts[idx] > 4.0
            hov = gfx.mouse_enabled and gfx.point_in_rect(gfx.mouse_x, gfx.mouse_y, (px, paw_y, pw, 34))
            bg = (255, 188, 0) if raised else ((36, 46, 70) if hov else (24, 30, 46))
            fg = (12, 16, 24) if raised else ((255, 255, 255) if hov else (185, 202, 228))
            bd = (255, 214, 0) if hov else ((255, 235, 120) if raised else (52, 66, 98))
            gfx.fill_rect(px, paw_y, pw, 34, bg[0], bg[1], bg[2])
            gfx.draw_rect(px, paw_y, pw, 34, bd[0], bd[1], bd[2], thickness=(2 if hov else 1))
            gfx.render_text(f"{btn_lbl}:{leg_lbl}", px + pw // 2, paw_y + 10, gfx.font_small, fg[0], fg[1], fg[2], align="center_both")
            gfx.render_text(
                f"+{int(lifts[idx])}mm" if raised else "DOWN",
                px + pw // 2, paw_y + 24, gfx.font_small, fg[0], fg[1], fg[2], align="center_both",
            )
            gfx.register_hotspot(px, paw_y, pw, 34, on_click=lambda li=idx, ll=leg_lbl: self._toggle_paw(app, li, ll))

        # Live Pose Readout Box (h=62)
        box_y = top_y + 78
        dp = self.sim_robot.dance_pose
        gfx.fill_rect(rx, box_y, rw, 62, 18, 22, 34)
        gfx.draw_rect(rx, box_y, rw, 62, 44, 58, 88)
        gfx.render_text("LIVE 6-DOF POSE TARGET", rx + 10, box_y + 10, gfx.font_small, 0, 229, 255, align="left_mid")
        gfx.render_text(
            f"P:{dp.get('pitch',0):+4.0f}° R:{dp.get('roll',0):+4.0f}° Y:{dp.get('yaw',0):+4.0f}°",
            rx + 10, box_y + 26, gfx.font_mono, 215, 230, 250, align="left_mid",
        )
        gfx.render_text(
            f"Lean X:{dp.get('shift_x',0):+4.0f} Y:{dp.get('shift_y',0):+4.0f} Z:{dp.get('z_off',0):+4.0f}",
            rx + 10, box_y + 41, gfx.font_mono, 215, 230, 250, align="left_mid",
        )
        has_slide = any(abs(v) > 0.5 for v in dp.get("foot_x", (0, 0, 0, 0))) or any(abs(v) > 0.5 for v in dp.get("foot_y", (0, 0, 0, 0)))
        sc = (0, 230, 118) if has_slide else (255, 214, 0)
        gfx.render_text(
            f"Step:{self.sequencer.step_duration_ms}ms  {'[SPOT SLIDE]' if has_slide else '[MANUAL]'}",
            rx + 10, box_y + 54, gfx.font_mono, sc[0], sc[1], sc[2], align="left_mid",
        )

        # Spot Preset Step Picker & Stamp Row (h=28): [<] [+ STEP: SIDE SHUFFLE] [>]
        pre_y = top_y + 144
        nav_w = 26
        mid_w = rw - nav_w * 2 - 8
        pname = self.sequencer.active_preset["name"]
        gfx.draw_interactive_button(
            rx, pre_y, nav_w, 28, "<",
            active=False, idle_bg=(32, 42, 66), font=gfx.font_small,
            on_click=lambda: self._cycle_preset_step(app, -1),
        )
        gfx.draw_interactive_button(
            rx + nav_w + 4, pre_y, mid_w, 28, f"+ STEP: {pname}",
            active=True, active_bg=(28, 128, 165), active_fg=(255, 255, 255), font=gfx.font_small,
            on_click=lambda: self._add_preset_step(app),
        )
        gfx.draw_interactive_button(
            rx + nav_w + 4 + mid_w + 4, pre_y, nav_w, 28, ">",
            active=False, idle_bg=(32, 42, 66), font=gfx.font_small,
            on_click=lambda: self._cycle_preset_step(app, 1),
        )

        # Clickable Quick Action Buttons (2x2 grid, h=30 each)
        act_y = top_y + 176
        act_w = (rw - 6) // 2
        is_pl = self.sequencer.playing
        gfx.draw_interactive_button(
            rx, act_y, act_w, 30, "[A] CAPTURE KEY",
            active=True, active_bg=(0, 175, 215), active_fg=(255, 255, 255), font=gfx.font_small,
            on_click=lambda: self._capture_keyframe(app),
        )
        gfx.draw_interactive_button(
            rx + act_w + 6, act_y, act_w, 30, "[Y] STOP DANCE" if is_pl else "[Y] PLAY LOOP",
            active=is_pl, active_bg=(0, 210, 115), active_fg=(10, 16, 24), idle_bg=(28, 44, 66), font=gfx.font_small,
            on_click=lambda: self._toggle_play(app),
        )
        gfx.draw_interactive_button(
            rx, act_y + 34, act_w, 30, "[B] DEL LAST",
            active=False, idle_bg=(56, 36, 28), font=gfx.font_small,
            on_click=lambda: self._delete_last_key(app),
        )
        gfx.draw_interactive_button(
            rx + act_w + 6, act_y + 34, act_w, 30, "[ST] NEXT DANCE",
            active=False, idle_bg=(56, 30, 74), font=gfx.font_small,
            on_click=lambda: self._cycle_slot(app),
        )

        # ---------------------------------------------------------------------
        # 3. BOTTOM FULL-WIDTH DANCE TIMELINE STRIP (14, 342, 612, 58)
        # ---------------------------------------------------------------------
        bx, by, bw, bh = 14, 342, SCREEN_W - 28, 58
        gfx.fill_rect(bx, by, bw, bh, 16, 20, 32)
        t_bd = (0, 230, 118) if is_pl else (213, 0, 249)
        gfx.draw_rect(bx, by, bw, bh, t_bd[0], t_bd[1], t_bd[2])

        gfx.render_text(
            f"DANCE SLOT: {self.sequencer.slot_name}",
            bx + 10, by + 13, gfx.font_small, 255, 255, 255, align="left_mid",
        )
        st_txt = "PLAYING LIVE!" if (is_pl and self.physical_live) else ("PLAYING (3D SIM)" if is_pl else "POSING / RECORD")
        st_col = (255, 130, 60) if (is_pl and self.physical_live) else ((0, 230, 118) if is_pl else (232, 92, 255))
        gfx.render_text(st_txt, bx + 240, by + 13, gfx.font_small, st_col[0], st_col[1], st_col[2], align="left_mid")
        gfx.render_text(
            f"R3: COG Mount / Hold: AUTO-COG ({auto_tag})",
            bx + bw - 10, by + 13, gfx.font_small, 175, 195, 222, align="right_mid",
        )

        # Keyframe blocks
        tx, ty, tw, th = bx + 10, by + 26, bw - 20, 24
        gfx.fill_rect(tx, ty, tw, th, 10, 14, 24)
        gfx.draw_rect(tx, ty, tw, th, 42, 56, 86)

        frames = self.sequencer.frames
        if not frames:
            gfx.render_text(
                "Empty slot — Pose w/ D-Pad, R-Stick & Paws (L3:Center), press [A] to Capture!",
                tx + tw // 2, ty + th // 2, gfx.font_small, 165, 185, 215, align="center_both",
            )
            return

        n = len(frames)
        cur = self.sequencer.cur_idx % n
        max_vis = min(n, 16)
        start_k = max(0, min(n - max_vis, cur - max_vis // 2))
        slot_w = min(44, (tw - 60) // max(1, max_vis))
        for j in range(max_vis):
            k = start_k + j
            fx = tx + 3 + j * slot_w
            is_cur = (k == cur)
            has_paw = any(v > 6.0 for v in frames[k]["lifts"])
            has_sl = any(abs(v) > 0.5 for v in frames[k].get("foot_x", (0, 0, 0, 0))) or any(abs(v) > 0.5 for v in frames[k].get("foot_y", (0, 0, 0, 0)))
            if is_cur and is_pl:
                fbg, ffg = (0, 210, 125), (10, 16, 24)
            elif is_cur:
                fbg, ffg = (213, 0, 249), (255, 255, 255)
            elif has_sl:
                fbg, ffg = (18, 108, 146), (225, 248, 255)
            elif has_paw:
                fbg, ffg = (128, 86, 24), (255, 232, 160)
            else:
                fbg, ffg = (34, 48, 78), (205, 222, 248)
            gfx.fill_rect(fx + 1, ty + 2, slot_w - 3, th - 4, fbg[0], fbg[1], fbg[2])
            gfx.render_text(f"{k + 1}", fx + (slot_w - 2) // 2, ty + th // 2, gfx.font_small, ffg[0], ffg[1], ffg[2], align="center_both")
            gfx.register_hotspot(
                fx + 1, ty + 2, slot_w - 3, th - 4,
                on_click=lambda ki=k: self._load_keyframe_preview(app, ki),
            )

        gfx.render_text(f"{n} KEYS", tx + tw - 6, ty + th // 2, gfx.font_small, 175, 200, 235, align="right_mid")

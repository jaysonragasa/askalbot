"""Autonomous Pet-Life IDLE behavior engine & UI sub-tab inside 6. DANCE."""

import math
import time
import random

from ..constants import SCREEN_W
from askal_sim.sim_robot import SimRobot, MODE_STAND, MODE_WALK, MODE_TROT
from askal_sim.world3d import World3D
from askal_sim.renderer3d import Renderer3D, CAM_ORBIT


ENERGY_PRESETS = [
    {"name": "CALM",    "max_move": 0.28, "att_scale": 0.65, "pause_mult": 1.35},
    {"name": "CURIOUS", "max_move": 0.38, "att_scale": 0.85, "pause_mult": 1.00},
    {"name": "PLAYFUL", "max_move": 0.50, "att_scale": 1.00, "pause_mult": 0.78},
]


class IdleBehaviorEngine:
    """Organic finite-state pet behavior generator with subtle, non-full-throttle movements."""

    def __init__(self):
        self.rng = random.Random()
        self.state_name = "BREATHE"
        self.state_label = "Resting & Breathing"
        self.state_timer = 0.0
        self.state_dur = 2.4
        self.breath_t = 0.0

        # Current target command tuple
        self.tgt_fwd = 0.0
        self.tgt_turn = 0.0
        self.tgt_strafe = 0.0
        self.tgt_pitch = 0.0   # degrees
        self.tgt_roll = 0.0    # degrees
        self.tgt_sx = 0.0      # mm
        self.tgt_sy = 0.0      # mm
        self.tgt_sz = 0.0      # mm

        # Smoothly interpolated live outputs
        self.fwd = 0.0
        self.turn = 0.0
        self.strafe = 0.0
        self.pitch = 0.0
        self.roll = 0.0
        self.sx = 0.0
        self.sy = 0.0
        self.sz = 0.0

        # Track approximate wander displacement so robot tends to stay near home spot
        self._wander_x = 0.0
        self._wander_y = 0.0

    def pick_next(self, allow_roam=True, energy_idx=1):
        ep = ENERGY_PRESETS[energy_idx % len(ENERGY_PRESETS)]
        mm = ep["max_move"]
        asc = ep["att_scale"]
        pm = ep["pause_mult"]

        # Reset targets before choosing new micro-behavior
        self.tgt_fwd = 0.0
        self.tgt_turn = 0.0
        self.tgt_strafe = 0.0
        self.tgt_pitch = 0.0
        self.tgt_roll = 0.0
        self.tgt_sx = 0.0
        self.tgt_sy = 0.0
        self.tgt_sz = 0.0
        self.state_timer = 0.0

        # Avoid picking two moving actions back-to-back so pauses feel natural & pet-like
        was_moving = self.state_name in ("WALK", "ROTATE", "STRAFE")

        choices = [
            ("BREATHE", 22),
            ("LOOK_SIDE", 22),
            ("LOOK_UP_DN", 18),
            ("SNIFF", 14),
            ("SWAY", 14),
            ("STRETCH", 10),
        ]
        if allow_roam and not was_moving:
            choices.extend([
                ("WALK", 22),
                ("ROTATE", 20),
                ("STRAFE", 16),
            ])

        total_w = sum(w for _, w in choices)
        r = self.rng.uniform(0.0, total_w)
        picked = "BREATHE"
        acc = 0.0
        for name, w in choices:
            acc += w
            if r <= acc:
                picked = name
                break
        self.state_name = picked

        if picked == "BREATHE":
            self.state_label = "Calm Breathing"
            self.state_dur = self.rng.uniform(2.0, 3.6) * pm
        elif picked == "LOOK_SIDE":
            side = self.rng.choice((-1.0, 1.0))
            self.state_label = "Looking Left" if side < 0 else "Looking Right"
            self.tgt_roll = side * self.rng.uniform(6.0, 10.5) * asc
            self.tgt_pitch = self.rng.uniform(-3.0, 5.5) * asc
            self.tgt_sy = -side * self.rng.uniform(5.0, 9.5) * asc
            self.state_dur = self.rng.uniform(2.0, 3.2) * pm
        elif picked == "LOOK_UP_DN":
            up = self.rng.choice((-1.0, 1.0))
            self.state_label = "Looking Up" if up > 0 else "Peeking Down"
            self.tgt_pitch = up * self.rng.uniform(7.5, 11.5) * asc
            self.tgt_roll = self.rng.uniform(-4.0, 4.0) * asc
            self.tgt_sx = -up * self.rng.uniform(3.0, 7.0) * asc
            self.state_dur = self.rng.uniform(1.8, 3.0) * pm
        elif picked == "SNIFF":
            self.state_label = "Curious Sniff"
            self.tgt_pitch = -self.rng.uniform(9.0, 12.5) * asc
            self.tgt_sx = self.rng.uniform(6.0, 10.0) * asc
            self.tgt_sz = self.rng.uniform(5.0, 9.0) * asc
            self.state_dur = self.rng.uniform(1.8, 2.8) * pm
        elif picked == "SWAY":
            side = self.rng.choice((-1.0, 1.0))
            self.state_label = "Shifting Weight"
            self.tgt_sy = side * self.rng.uniform(7.0, 12.0) * asc
            self.tgt_roll = -side * self.rng.uniform(4.5, 7.5) * asc
            self.tgt_sz = self.rng.uniform(3.0, 6.0) * asc
            self.state_dur = self.rng.uniform(1.8, 2.8) * pm
        elif picked == "STRETCH":
            self.state_label = "Gentle Stretch"
            self.tgt_pitch = -self.rng.uniform(10.0, 13.0) * asc
            self.tgt_sx = -self.rng.uniform(5.0, 9.0) * asc
            self.tgt_sz = self.rng.uniform(10.0, 15.0) * asc
            self.state_dur = self.rng.uniform(2.2, 3.2) * pm
        elif picked == "WALK":
            # Gently bias backward if wandered forward too far so robot stays near start zone
            if self._wander_x > 1.2:
                dir_f = -1.0
            elif self._wander_x < -1.2:
                dir_f = 1.0
            else:
                dir_f = 1.0 if self.rng.random() < 0.72 else -1.0
            mag = self.rng.uniform(0.68, 1.0) * mm
            self.tgt_fwd = dir_f * mag
            self.tgt_turn = self.rng.uniform(-0.22, 0.22) * mm
            self.state_label = "Strolling Forward" if dir_f > 0 else "Stepping Back"
            self.state_dur = self.rng.uniform(1.6, 2.7)
        elif picked == "ROTATE":
            dir_t = self.rng.choice((-1.0, 1.0))
            mag = self.rng.uniform(0.70, 1.0) * mm
            self.tgt_turn = dir_t * mag
            self.state_label = "Turning Right" if dir_t > 0 else "Turning Left"
            self.state_dur = self.rng.uniform(1.3, 2.3)
        elif picked == "STRAFE":
            if self._wander_y > 1.0:
                dir_s = -1.0
            elif self._wander_y < -1.0:
                dir_s = 1.0
            else:
                dir_s = self.rng.choice((-1.0, 1.0))
            mag = self.rng.uniform(0.72, 1.0) * mm
            self.tgt_strafe = dir_s * mag
            self.state_label = "Sidestep Right" if dir_s > 0 else "Sidestep Left"
            self.state_dur = self.rng.uniform(1.2, 2.1)

    def update(self, dt, active=True, allow_roam=True, energy_idx=1):
        self.breath_t += dt
        if not active:
            # Smoothly relax back to neutral stand when paused
            decay = min(1.0, 6.0 * dt)
            self.fwd += (0.0 - self.fwd) * decay
            self.turn += (0.0 - self.turn) * decay
            self.strafe += (0.0 - self.strafe) * decay
            self.pitch += (0.0 - self.pitch) * decay
            self.roll += (0.0 - self.roll) * decay
            self.sx += (0.0 - self.sx) * decay
            self.sy += (0.0 - self.sy) * decay
            self.sz += (0.0 - self.sz) * decay
            return

        self.state_timer += dt
        if self.state_timer >= self.state_dur:
            self.pick_next(allow_roam=allow_roam, energy_idx=energy_idx)

        # If user turned ROAMING off mid-walk, immediately cancel translational motion!
        if not allow_roam and self.state_name in ("WALK", "ROTATE", "STRAFE"):
            self.pick_next(allow_roam=False, energy_idx=energy_idx)

        # Smooth organic ramp (never snappy or harsh on servos!)
        a_move = min(1.0, 5.5 * dt)
        a_pose = min(1.0, 3.6 * dt)

        # Soft fade-out in the last 0.35s of walking states for gentle stops
        rem = max(0.0, self.state_dur - self.state_timer)
        fade = min(1.0, rem / 0.35) if self.state_name in ("WALK", "ROTATE", "STRAFE") else 1.0

        self.fwd += (self.tgt_fwd * fade - self.fwd) * a_move
        self.turn += (self.tgt_turn * fade - self.turn) * a_move
        self.strafe += (self.tgt_strafe * fade - self.strafe) * a_move

        # Subtle living breathing cycle added on top of z_off!
        breath_z = math.sin(self.breath_t * 2.0) * 2.2
        breath_p = math.sin(self.breath_t * 1.1) * 1.1

        self.pitch += ((self.tgt_pitch + breath_p) - self.pitch) * a_pose
        self.roll += (self.tgt_roll - self.roll) * a_pose
        self.sx += (self.tgt_sx - self.sx) * a_pose
        self.sy += (self.tgt_sy - self.sy) * a_pose
        self.sz += ((self.tgt_sz + breath_z) - self.sz) * a_pose

        self._wander_x += self.fwd * dt
        self._wander_y += self.strafe * dt

    @property
    def is_moving(self):
        return (abs(self.fwd) > 0.05) or (abs(self.turn) > 0.05) or (abs(self.strafe) > 0.05)


class IdleSubPage:
    """IDLE (Pet Life) sub-tab rendered inside 6. DANCE."""

    def __init__(self):
        self.world = World3D()
        self.sim_robot = SimRobot(preset_idx=1)
        self.renderer = None
        self.engine = IdleBehaviorEngine()

        self.running = True
        self.physical_live = False
        self.allow_roam = True       # ON = subtle walk/turn/strafe; OFF = desk-safe look/breathe only!
        self.energy_idx = 1          # 0=CALM, 1=CURIOUS, 2=PLAYFUL
        self.use_trot = False        # False = steady 4-Beat WALK (gentler!), True = 2-Beat TROT
        self._last_sent_gait = None
        self._last_t = time.time()

    def _ensure_renderer(self, gfx):
        if self.renderer is None:
            self.renderer = Renderer3D(gfx)
            self.renderer.set_viewport(15, 97, 344, 240)
            self.renderer.cam.mode = CAM_ORBIT
            self.renderer.cam.orbit_yaw = 2.42
            self.renderer.cam.orbit_pitch = 0.36
            self.renderer.cam.zoom = 1.08
            self.renderer.cam.snap_to(self.sim_robot)

    def _sync_sim_geometry_from_real(self, app):
        with app.robot.lock:
            lnk = dict(app.robot.linkage)
            ix, iy, iz = app.robot.init_x, app.robot.init_y, app.robot.init_z
        cfg = self.sim_robot.cfg
        for k in ("bodyL", "bodyW", "coxa", "femur", "tibia", "horn", "rod", "cowbell", "s2x", "s2y"):
            if k in lnk:
                cfg[k] = lnk[k]
        cfg["name"] = "MG90S" if cfg["bodyL"] < 195.0 else "MG996R"
        cfg["bodyH"] = 42.0 if cfg["bodyL"] < 195.0 else 56.0
        self.sim_robot.init_x = ix
        self.sim_robot.init_y = iy
        self.sim_robot.init_z = iz

    def on_leave(self, app):
        self.physical_live = False
        self._last_sent_gait = None
        app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)

    def _toggle_physical_live(self, app):
        if self.physical_live:
            self.physical_live = False
            self._last_sent_gait = None
            app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)
            app.sound.play_tick(0)
            app.show_toast("IDLE LIVE: OFF (3D Preview Only — Robot Stopped)")
            return

        bound_bots = app.robot.get_bound_robots()
        with app.robot.lock:
            target = app.robot.control_target
            any_armed = any(
                b["armed"] for b in bound_bots
                if target == "ALL" or b["id"] == target
            ) or app.robot.armed

        if not bound_bots or not any_armed:
            app.sound.play_error()
            app.show_toast("ARM ROBOT FIRST ON [1. MAIN] BEFORE IDLE LIVE!", 2.2)
            return

        want_mode = "TROT" if self.use_trot else "WALK"
        app.robot.set_mode_async(want_mode)
        self._last_sent_gait = want_mode
        self.physical_live = True
        self.running = True
        app.sound.play_armed()
        roam_tag = "Roaming ON" if self.allow_roam else "Desk-Safe (No Walk)"
        app.show_toast(f"IDLE PET LIFE: LIVE! ({roam_tag})", 2.2)

    def _toggle_roam(self, app):
        self.allow_roam = not self.allow_roam
        app.sound.play_tick(2 if self.allow_roam else 1)
        app.show_toast(
            "ROAMING: ON (Subtle Walk / Turn / Strafe)"
            if self.allow_roam
            else "ROAMING: OFF (Desk-Safe Look & Breathe Only)"
        )

    def _cycle_energy(self, app):
        self.energy_idx = (self.energy_idx + 1) % len(ENERGY_PRESETS)
        ep = ENERGY_PRESETS[self.energy_idx]
        app.sound.play_tick(self.energy_idx + 1)
        app.show_toast(f"IDLE ENERGY: {ep['name']} (Max {int(ep['max_move'] * 100)}% throttle)")

    def _toggle_gait(self, app):
        self.use_trot = not self.use_trot
        want_mode = "TROT" if self.use_trot else "WALK"
        if self.physical_live:
            app.robot.set_mode_async(want_mode)
            self._last_sent_gait = want_mode
        app.sound.play_tick(2 if self.use_trot else 1)
        app.show_toast(f"IDLE GAIT: {'TROT (2-Beat)' if self.use_trot else 'WALK (4-Beat Gentle)'}")

    def _trigger_next(self, app):
        self.running = True
        self.engine.pick_next(allow_roam=self.allow_roam, energy_idx=self.energy_idx)
        app.sound.play_tick(2)
        app.show_toast(f"NEXT ACTION: {self.engine.state_label}", 1.4)

    def _toggle_pause(self, app):
        self.running = not self.running
        app.sound.play_tick(2 if self.running else 0)
        app.show_toast("IDLE LIFE: RESUMED" if self.running else "IDLE LIFE: PAUSED")

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if app.just_pressed("L3"):
            self._toggle_physical_live(app)
        if app.just_pressed("Y"):
            self._toggle_pause(app)
        if app.just_pressed("A") and not getattr(app, "mouse_clicked_hotspot", False):
            self._trigger_next(app)
        if app.just_pressed("B"):
            self._toggle_roam(app)
        if app.just_pressed("START") and not app.buttons["F"]:
            self._cycle_energy(app)

        # Step organic idle behavior engine!
        self.engine.update(dt, active=self.running, allow_roam=self.allow_roam, energy_idx=self.energy_idx)
        eng = self.engine

        # Drive 3D preview robot cleanly
        self._sync_sim_geometry_from_real(app)
        if eng.is_moving:
            self.sim_robot.set_dance_mode(False)
            self.sim_robot.set_mode(MODE_TROT if self.use_trot else MODE_WALK)
            self.sim_robot.joy_fwd = eng.fwd
            self.sim_robot.joy_turn = eng.turn
            self.sim_robot.joy_strafe = eng.strafe
            self.sim_robot.joy_pitch = eng.pitch / 16.0
            self.sim_robot.joy_roll = eng.roll / 16.0
        else:
            self.sim_robot.set_dance_mode(True)
            self.sim_robot.dance_pose = {
                "pitch": eng.pitch,
                "roll": eng.roll,
                "shift_x": eng.sx,
                "shift_y": eng.sy,
                "z_off": eng.sz,
                "lifts": [0.0, 0.0, 0.0, 0.0],
            }

        # Keep 3D sim robot softly tethered near spawn so it stays framed in preview
        if math.hypot(self.sim_robot.world_x, self.sim_robot.world_y) > 950.0:
            self.sim_robot.world_x *= 0.992
            self.sim_robot.world_y *= 0.992
        self.sim_robot.update(dt, self.world)

        # Stream gentle autonomous movements live to physical robot when LIVE is ON!
        if self.physical_live:
            with app.robot.lock:
                still_armed = app.robot.armed
            if not still_armed:
                self.physical_live = False
                app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)
                app.show_toast("ROBOT DISARMED — IDLE LIVE TURNED OFF")
            else:
                want_mode = "TROT" if self.use_trot else "WALK"
                if self._last_sent_gait != want_mode:
                    app.robot.set_mode_async(want_mode)
                    self._last_sent_gait = want_mode
                app.robot.set_control(
                    fwd=eng.fwd,
                    turn=eng.turn,
                    strafe=eng.strafe,
                    pitch=max(-1.0, min(1.0, eng.pitch / 15.0)),
                    roll=max(-1.0, min(1.0, eng.roll / 15.0)),
                    step=0,
                    sx=0.0 if eng.is_moving else eng.sx,
                    sy=0.0 if eng.is_moving else eng.sy,
                    sz=0.0 if eng.is_moving else eng.sz,
                    lifts=None,
                )
        else:
            app.robot.set_control(0.0, 0.0, 0.0, 0.0, 0.0, 0)

        return False

    def render(self, app, gfx, top_y=96):
        self._ensure_renderer(gfx)

        now = time.time()
        dt = max(0.005, min(0.05, now - self._last_t))
        self._last_t = now
        self.renderer.cam.update(dt, self.sim_robot)

        eng = self.engine
        ep = ENERGY_PRESETS[self.energy_idx]

        # ---------------------------------------------------------------------
        # 1. LEFT PANEL: Live 3D Autonomous Pet Preview (14, 96, 346, 242)
        # ---------------------------------------------------------------------
        vx, vy, vw, vh = 14, top_y, 346, 242
        self.renderer.set_viewport(vx + 1, vy + 1, vw - 2, vh - 2)
        self.renderer.render_scene(self.sim_robot, self.world, simple_studio=True)

        border_col = (255, 110, 48) if self.physical_live else (0, 229, 255)
        gfx.draw_rect(vx, vy, vw, vh, border_col[0], border_col[1], border_col[2], thickness=2)

        # Top behavior status badge inside 3D viewport
        gfx.fill_rect(vx + 6, vy + 6, vw - 12, 22, 10, 14, 24, 200)
        st_col = (0, 230, 118) if self.running else (255, 196, 0)
        gfx.render_text(
            f"PET ACTION: {eng.state_label}" if self.running else "PAUSED — NEUTRAL STAND",
            vx + 12, vy + 17, gfx.font_small, st_col[0], st_col[1], st_col[2], align="left_mid",
        )
        rem_s = max(0.0, eng.state_dur - eng.state_timer)
        gfx.render_text(
            f"{rem_s:.1f}s",
            vx + vw - 12, vy + 17, gfx.font_mono, 185, 205, 235, align="right_mid",
        )

        # Bottom mini telemetry bar inside viewport
        gfx.fill_rect(vx + 6, vy + vh - 24, vw - 12, 18, 10, 14, 24, 188)
        gfx.render_text(
            f"Fwd:{eng.fwd:+.2f} Trn:{eng.turn:+.2f} Strf:{eng.strafe:+.2f} | P:{eng.pitch:+.0f}° R:{eng.roll:+.0f}°",
            vx + vw // 2, vy + vh - 15, gfx.font_small, 175, 205, 238, align="center_both",
        )

        # ---------------------------------------------------------------------
        # 2. RIGHT PANEL: Physical Live + Desk-Safe Roam + Energy + Gait
        # ---------------------------------------------------------------------
        rx = 368
        rw = SCREEN_W - 14 - rx  # 258 px

        # Big [L3] PHYSICAL LIVE Toggle
        live_hov = gfx.mouse_enabled and gfx.point_in_rect(gfx.mouse_x, gfx.mouse_y, (rx, top_y, rw, 44))
        if self.physical_live:
            pulse = int(30 * abs(math.sin(now * 5.0)))
            gfx.fill_rect(rx, top_y, rw, 44, min(255, 195 + pulse), 48, 36)
            gfx.draw_rect(rx, top_y, rw, 44, 255, 214, 0, thickness=2)
            gfx.render_text("[L3] IDLE LIVE: ON!", rx + rw // 2, top_y + 14, gfx.font_btn, 255, 255, 255, align="center_both")
            gfx.render_text("Real robot wandering gently!", rx + rw // 2, top_y + 32, gfx.font_small, 255, 235, 190, align="center_both")
        else:
            gfx.fill_rect(rx, top_y, rw, 44, 32 if live_hov else 22, 46 if live_hov else 32, 72 if live_hov else 52)
            bd = (255, 214, 0) if live_hov else (0, 229, 255)
            gfx.draw_rect(rx, top_y, rw, 44, bd[0], bd[1], bd[2], thickness=2)
            gfx.render_text("[L3] IDLE LIVE: OFF", rx + rw // 2, top_y + 14, gfx.font_btn, 0, 229, 255, align="center_both")
            gfx.render_text("Safe 3D Preview — Click/L3 for real bot", rx + rw // 2, top_y + 32, gfx.font_small, 170, 192, 220, align="center_both")
        gfx.register_hotspot(rx, top_y, rw, 44, on_click=lambda: self._toggle_physical_live(app))

        # Roaming Toggle (Floor vs Desk-Safe)
        gfx.draw_interactive_button(
            rx, top_y + 52, rw, 36,
            "[B] ROAMING: ON (Walk/Turn/Strafe)" if self.allow_roam else "[B] ROAMING: OFF (Desk-Safe Look)",
            active=self.allow_roam,
            active_bg=(0, 195, 120),
            active_fg=(10, 16, 24),
            idle_bg=(48, 38, 24),
            font=gfx.font_small,
            on_click=lambda: self._toggle_roam(app),
        )

        # Energy Level Toggle
        gfx.draw_interactive_button(
            rx, top_y + 94, rw, 36,
            f"[START] ENERGY: {ep['name']} (Max {int(ep['max_move'] * 100)}%)",
            active=False,
            idle_bg=(32, 42, 68),
            font=gfx.font_small,
            on_click=lambda: self._cycle_energy(app),
        )

        # Gait Toggle (4-Beat Walk vs 2-Beat Trot)
        gfx.draw_interactive_button(
            rx, top_y + 136, rw, 36,
            f"IDLE GAIT: {'TROT (2-Beat)' if self.use_trot else 'WALK (4-Beat Gentle)'}",
            active=False,
            idle_bg=(38, 32, 64),
            font=gfx.font_small,
            on_click=lambda: self._toggle_gait(app),
        )

        # Play/Pause + Next Action buttons
        hw = (rw - 6) // 2
        gfx.draw_interactive_button(
            rx, top_y + 180, hw, 62,
            "[Y] PAUSE" if self.running else "[Y] RESUME",
            active=self.running,
            active_bg=(0, 185, 225),
            active_fg=(10, 14, 22),
            idle_bg=(36, 44, 62),
            font=gfx.font_label,
            on_click=lambda: self._toggle_pause(app),
        )
        gfx.draw_interactive_button(
            rx + hw + 6, top_y + 180, hw, 62,
            "[A] NEXT\nACTION".replace("\n", " "),
            active=False,
            idle_bg=(56, 36, 74),
            font=gfx.font_label,
            on_click=lambda: self._trigger_next(app),
        )

        # ---------------------------------------------------------------------
        # 3. BOTTOM PROGRESS & BEHAVIOR TIMELINE BAR (14, 344, 612, 56)
        # ---------------------------------------------------------------------
        bx, by, bw, bh = 14, 344, SCREEN_W - 28, 56
        gfx.fill_rect(bx, by, bw, bh, 16, 20, 32)
        gfx.draw_rect(bx, by, bw, bh, 0, 229, 255 if self.running else 95)

        gfx.render_text(
            f"PET LIFE: {eng.state_label}",
            bx + 12, by + 14, gfx.font_small, 255, 255, 255, align="left_mid",
        )
        gfx.render_text(
            "Breathe | Look | Sniff | Stretch | Walk | Turn | Strafe",
            bx + bw - 12, by + 14, gfx.font_small, 155, 182, 215, align="right_mid",
        )

        # Smooth action countdown bar
        px, py, pw, ph = bx + 12, by + 29, bw - 24, 16
        gfx.fill_rect(px, py, pw, ph, 10, 14, 24)
        gfx.draw_rect(px, py, pw, ph, 42, 58, 88)
        ratio = max(0.0, min(1.0, eng.state_timer / max(0.1, eng.state_dur)))
        fill_w = int((pw - 2) * ratio)
        bar_col = (255, 171, 0) if eng.is_moving else (0, 229, 255)
        if fill_w > 0:
            gfx.fill_rect(px + 1, py + 1, fill_w, ph - 2, bar_col[0], bar_col[1], bar_col[2])
        gfx.render_text(
            f"{eng.state_name}  ({int(ratio * 100)}%)",
            px + pw // 2, py + ph // 2, gfx.font_small, 255, 255, 255, align="center_both",
        )

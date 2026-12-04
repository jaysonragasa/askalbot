#!/usr/bin/env python3
"""AskalBot 3D Quadruped Simulator — Standalone Anbernic RG35XX H Application.

Full 3D explorable robotics test park + exact 3DOF 4-bar parallel linkage AskalBot
with Walk (4-beat), Trot (2-beat), Run/Sprint, Jump/Hop, Car-Turn, Crab Strafe,
True 3D Body Pitch & Roll, live Center-of-Gravity (COG) Stability Physics + Battery
Mount Presets, Keyframe Dance Studio Sequencer, and DJI CSC 1.5s Arm/Disarm.
"""

import os
import sys
import time
import ctypes

# Ensure imports work regardless of CWD (/mnt/mmc or application folder)
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)
if "/mnt/mmc" not in sys.path:
    sys.path.insert(0, "/mnt/mmc")

from askal_ui.constants import BTN_MAP, CURVE_NAMES
from askal_ui.sdl_gfx import SdlGfx, sdl
from askal_ui.audio import SoundFX
from askal_ui.device_battery import DeviceBattery

from askal_sim.sim_robot import (
    SimRobot,
    MODE_STAND,
    MODE_WALK,
    MODE_TROT,
    MODE_SLEEP,
)
from askal_sim.world3d import World3D
from askal_sim.renderer3d import Renderer3D, CAM_NAMES, CAM_ORBIT
from askal_sim.sim_hud import SimHud
from askal_sim.dance_sequencer import DanceSequencer


def _apply_deadzone(val, dz=0.14):
    if abs(val) < dz:
        return 0.0
    sign = 1.0 if val > 0.0 else -1.0
    return sign * (abs(val) - dz) / (1.0 - dz)


def main():
    gfx = SdlGfx(title=b"AskalBot 3D Sim")
    sfx = SoundFX(sdl)
    battery = DeviceBattery()

    world = World3D()
    robot = SimRobot(preset_idx=1)  # Start with MG90S Mini (Bottom-Center COG!) — START toggles MG996R!
    renderer = Renderer3D(gfx)
    hud = SimHud(gfx, battery)
    sequencer = DanceSequencer()

    # Open gamepad joystick 0
    joy = None
    if sdl.SDL_NumJoysticks() > 0:
        joy = sdl.SDL_JoystickOpen(0)
    num_buttons = sdl.SDL_JoystickNumButtons(joy) if joy else 0
    num_axes = sdl.SDL_JoystickNumAxes(joy) if joy else 0

    renderer.cam.snap_to(robot)
    sfx.play_armed()

    # Input & UI states
    prev_btns = set()
    prev_hat = 0
    strafe_mode = False
    csc_start = None
    csc_last_step = -1
    csc_latched = False
    x_hold_start = None
    start_hold_start = None
    start_reset_fired = False
    r3_hold_start = None
    r3_auto_fired = False
    b_hold_start = None
    b_clear_fired = False
    dance_z_off = 0.0
    dance_lifts = [0.0, 0.0, 0.0, 0.0]

    toast_text = "ASKAL 3D SIM — L3: DANCE STUDIO | R3: COG"
    toast_until = time.time() + 2.6

    def show_toast(msg, duration=1.8):
        nonlocal toast_text, toast_until
        toast_text = msg
        toast_until = time.time() + duration

    event_buf = ctypes.create_string_buffer(64)
    running = True
    prev_t = time.time()
    fps_smooth = 60.0

    try:
        while running:
            now = time.time()
            dt = now - prev_t
            prev_t = now
            if dt <= 0.0:
                dt = 0.016
            inst_fps = 1.0 / max(0.001, dt)
            fps_smooth += (inst_fps - fps_smooth) * 0.12
            dt = min(dt, 0.05)

            # Drain SDL events cleanly
            while sdl.SDL_PollEvent(event_buf):
                etype = ctypes.cast(event_buf, ctypes.POINTER(ctypes.c_uint32)).contents.value
                if etype == 0x100:  # SDL_QUIT
                    running = False

            sdl.SDL_JoystickUpdate()
            battery.refresh()

            # Read current buttons, hat, and analog axes
            btns = set()
            if joy:
                for idx in range(num_buttons):
                    if sdl.SDL_JoystickGetButton(joy, idx):
                        name = BTN_MAP.get(idx)
                        if name:
                            btns.add(name)
                hat = sdl.SDL_JoystickGetHat(joy, 0)
                lx = _apply_deadzone(sdl.SDL_JoystickGetAxis(joy, 0) / 32767.0) if num_axes > 0 else 0.0
                ly = _apply_deadzone(sdl.SDL_JoystickGetAxis(joy, 1) / 32767.0) if num_axes > 1 else 0.0
                rx = _apply_deadzone(sdl.SDL_JoystickGetAxis(joy, 2) / 32767.0) if num_axes > 2 else 0.0
                ry = _apply_deadzone(sdl.SDL_JoystickGetAxis(joy, 3) / 32767.0) if num_axes > 3 else 0.0
            else:
                hat = 0
                lx = ly = rx = ry = 0.0

            just_pressed = btns - prev_btns
            just_released = prev_btns - btns

            # Clean Quit Combo: F + START
            if "F" in btns and "START" in btns:
                running = False
                break

            # F + Y = Cycle Swing Curve anytime
            if "F" in btns and "Y" in just_pressed:
                robot.cycle_swing_curve()
                sfx.play_tick(2)
                show_toast(f"CURVE: {CURVE_NAMES[robot.swing_curve]}")

            # L3 (or F + A) = Toggle DANCE STUDIO Mode!
            if ("L3" in just_pressed) or ("F" in btns and "A" in just_pressed):
                entering = not robot.dance_mode
                robot.set_dance_mode(entering)
                if entering:
                    sequencer.playing = False
                    dance_z_off = 0.0
                    dance_lifts = [0.0, 0.0, 0.0, 0.0]
                    renderer.cam.mode = CAM_ORBIT
                    renderer.cam.orbit_yaw = 2.55  # 3/4 front hero view!
                    renderer.cam.orbit_pitch = 0.34
                    sfx.play_bound()
                    show_toast(f"DANCE STUDIO — {sequencer.slot_name} (Y:Play A:Capture)", 2.4)
                else:
                    sequencer.playing = False
                    sfx.play_tick(1)
                    show_toast("EXITED DANCE STUDIO -> FREE ROAM")

            # R3 tap = Cycle COG Battery Mount; Hold 0.55s = Toggle AUTO-COG Balance!
            if "R3" in just_pressed:
                r3_hold_start = now
                r3_auto_fired = False
            if "R3" in btns and r3_hold_start is not None:
                if not r3_auto_fired and (now - r3_hold_start) >= 0.55:
                    r3_auto_fired = True
                    en = robot.toggle_auto_cog()
                    sfx.play_bound() if en else sfx.play_tick(0)
                    show_toast(f"AUTO-COG BALANCE: {'ON' if en else 'OFF (Manual Tipping!)'}")
            if "R3" in just_released and r3_hold_start is not None:
                if not r3_auto_fired:
                    mnt = robot.cycle_cog_mount()
                    sfx.play_tick(2)
                    show_toast(f"COG: {mnt['label']}")
                r3_hold_start = None
                r3_auto_fired = False

            # SELECT = Cycle Camera View anytime
            if "SELECT" in just_pressed:
                renderer.cam.cycle_mode()
                sfx.play_tick(2)
                show_toast(f"CAMERA: {CAM_NAMES[renderer.cam.mode]}")

            csc_progress = 0.0
            sprint_held = False

            # =================================================================
            # BRANCH A: DANCE STUDIO KEYFRAME BUILDER & PLAYER
            # =================================================================
            if robot.dance_mode:
                # L1/R1/L2/R2 toggle individual paw lifts (FL, FR, RL, RR)!
                paw_map = [("L1", 0, "FL"), ("R1", 1, "FR"), ("L2", 2, "RL"), ("R2", 3, "RR")]
                for btn_name, leg_i, leg_lbl in paw_map:
                    if btn_name in just_pressed:
                        sequencer.playing = False
                        lift_h = 56.0 if robot.cfg["name"] == "MG996R" else 44.0
                        dance_lifts[leg_i] = 0.0 if dance_lifts[leg_i] > 6.0 else lift_h
                        sfx.play_tick(3 if dance_lifts[leg_i] > 6.0 else 0)
                        show_toast(f"PAW {leg_lbl}: {'LIFTED' if dance_lifts[leg_i] > 6.0 else 'PLANTED'}", 1.2)

                # D-Pad Up/Down = Squat / Rise body height offset; Left/Right = Step Duration
                if hat & 1:
                    sequencer.playing = False
                    dance_z_off = max(-22.0, dance_z_off - 42.0 * dt)
                if hat & 4:
                    sequencer.playing = False
                    dance_z_off = min(32.0, dance_z_off + 42.0 * dt)
                if (hat & 8) and not (prev_hat & 8):
                    ms = sequencer.adjust_duration(-50)
                    sfx.play_tick(1)
                    show_toast(f"STEP DURATION: {ms} ms")
                if (hat & 2) and not (prev_hat & 2):
                    ms = sequencer.adjust_duration(+50)
                    sfx.play_tick(2)
                    show_toast(f"STEP DURATION: {ms} ms")

                # A = Capture Current Pose as Keyframe!
                if "A" in just_pressed and "F" not in btns:
                    sequencer.playing = False
                    dp = robot.dance_pose
                    ok = sequencer.capture(
                        pitch=dp["pitch"],
                        roll=dp["roll"],
                        shift_x=dp["shift_x"],
                        shift_y=dp["shift_y"],
                        z_off=dp["z_off"],
                        lifts=dp["lifts"],
                    )
                    if ok:
                        sfx.play_bound()
                        show_toast(f"CAPTURED KEY #{len(sequencer.frames)} ({sequencer.step_duration_ms}ms)")
                    else:
                        sfx.play_error()
                        show_toast("SLOT FULL (MAX 24 KEYS)")

                # Y = Play / Pause Dance Loop!
                if "Y" in just_pressed and "F" not in btns:
                    if len(sequencer.frames) < 2:
                        sfx.play_error()
                        show_toast("NEED AT LEAST 2 KEYFRAMES TO PLAY!")
                    else:
                        is_pl = sequencer.toggle_play()
                        sfx.play_armed() if is_pl else sfx.play_tick(0)
                        show_toast(f"PLAYING: {sequencer.slot_name}" if is_pl else "PAUSED DANCE")

                # B tap = Delete Last Keyframe; Hold 0.8s = Clear Slot!
                if "B" in just_pressed:
                    b_hold_start = now
                    b_clear_fired = False
                if "B" in btns and b_hold_start is not None:
                    if not b_clear_fired and (now - b_hold_start) >= 0.8:
                        b_clear_fired = True
                        sequencer.clear_slot()
                        sfx.play_disarmed()
                        show_toast(f"CLEARED SLOT: {sequencer.slot_name}")
                if "B" in just_released and b_hold_start is not None:
                    if not b_clear_fired:
                        if sequencer.delete_last():
                            sfx.play_unbound()
                            show_toast(f"DELETED LAST KEY ({len(sequencer.frames)} left)")
                        else:
                            sfx.play_error()
                    b_hold_start = None
                    b_clear_fired = False

                # START = Cycle Dance Slots (HAPPY GROOVE / WAVE HELLO / CUSTOM 1 / CUSTOM 2)
                if "START" in just_pressed and "F" not in btns:
                    sname = sequencer.cycle_slot()
                    sfx.play_tick(2)
                    show_toast(f"SLOT: {sname} ({len(sequencer.frames)} keys)")

                # X = Quick Exit Dance Studio to STAND
                if "X" in just_pressed:
                    sequencer.playing = False
                    robot.set_dance_mode(False)
                    sfx.play_estop()
                    show_toast("EXITED DANCE -> STAND")

                # Feed either Playback Interpolation OR Live Thumbstick Posing into robot.dance_pose
                if sequencer.playing:
                    pose_frame = sequencer.step_playback(dt)
                    if pose_frame is not None:
                        robot.dance_pose = pose_frame
                else:
                    robot.dance_pose = {
                        "pitch": -ry * 18.0,
                        "roll": rx * 18.0,
                        "shift_x": -ly * 26.0,
                        "shift_y": -lx * 24.0,  # Stick Right -> Shift body Right (-Y)
                        "z_off": dance_z_off,
                        "lifts": list(dance_lifts),
                    }

            # =================================================================
            # BRANCH B: FREE-ROAM 3D QUADRUPED LOCOMOTION
            # =================================================================
            else:
                # DJI-Style Dual-Stick CSC Arm / Disarm (Both Sticks Down-In 1.5s)
                csc_held = (lx > 0.65 and ly > 0.65 and rx < -0.65 and ry > 0.65)
                if csc_held:
                    if not csc_latched:
                        if csc_start is None:
                            csc_start = now
                            csc_last_step = -1
                        elapsed = now - csc_start
                        csc_progress = min(1.0, elapsed / 1.5)
                        step = int(elapsed / 0.5)
                        if step > csc_last_step and step < 3:
                            csc_last_step = step
                            sfx.play_tick(step)
                        if elapsed >= 1.5:
                            csc_latched = True
                            if robot.armed:
                                robot.disarm()
                                sfx.play_disarmed()
                                show_toast("DISARMED (PWM OFF)")
                            else:
                                robot.arm()
                                sfx.play_armed()
                                show_toast("ARMED -> SLEEP (Press R2: STAND)")
                else:
                    csc_start = None
                    csc_last_step = -1
                    csc_latched = False

                if "L1" in just_pressed:
                    if robot.set_mode(MODE_TROT):
                        show_toast("MODE: TROT (2-Beat Diagonal)")
                    else:
                        sfx.play_error()
                        show_toast("DISARMED — Hold CSC to ARM")

                if "L2" in just_pressed:
                    if robot.set_mode(MODE_WALK):
                        show_toast("MODE: WALK (4-Beat Crawl)")
                    else:
                        sfx.play_error()
                        show_toast("DISARMED — Hold CSC to ARM")

                if "R2" in just_pressed:
                    if robot.set_mode(MODE_STAND):
                        show_toast("MODE: STAND")
                    else:
                        sfx.play_error()
                        show_toast("DISARMED — Hold CSC to ARM")

                if "R1" in just_pressed:
                    if robot.set_mode(MODE_SLEEP):
                        show_toast("MODE: SLEEP (Folded)")

                if "B" in just_pressed:
                    if robot.trigger_jump():
                        sfx.play_tick(3)
                        world.spawn_dust(robot.world_x, robot.world_y, robot.ground_z, count=5, burst=1.1)

                if "Y" in just_pressed and "F" not in btns:
                    strafe_mode = not strafe_mode
                    sfx.play_tick(2 if strafe_mode else 1)
                    show_toast("L-STICK: CRAB STRAFE" if strafe_mode else "L-STICK: CAR-TURN")

                # START tap = Switch Robot Preset (MG996R <-> MG90S); Hold 0.8s = Reset Spawn
                if "START" in just_pressed and "F" not in btns:
                    start_hold_start = now
                    start_reset_fired = False
                if "START" in btns and "F" not in btns and start_hold_start is not None:
                    if not start_reset_fired and (now - start_hold_start) >= 0.8:
                        start_reset_fired = True
                        robot.reset_position()
                        renderer.cam.snap_to(robot)
                        sfx.play_bound()
                        show_toast("RESET TO SPAWN PAD")
                if "START" in just_released and start_hold_start is not None:
                    if not start_reset_fired:
                        robot.switch_preset()
                        sfx.play_bound()
                        show_toast(f"ROBOT: {robot.cfg['label']}")
                    start_hold_start = None
                    start_reset_fired = False

                # X = E-Stop (tap -> STAND; hold 1.2s -> Hard Disarm)
                if "X" in just_pressed:
                    x_hold_start = now
                    if robot.armed:
                        robot.set_mode(MODE_STAND)
                        sfx.play_estop()
                        show_toast("E-STOP -> STAND (Hold X: Disarm)")
                if "X" in btns and x_hold_start is not None and (now - x_hold_start) >= 1.2:
                    if robot.armed:
                        robot.disarm()
                        sfx.play_disarmed()
                        show_toast("HARD DISARMED!")
                    x_hold_start = None
                if "X" not in btns:
                    x_hold_start = None

                # D-Pad Up/Down adjusts Stand Height; Left/Right orbits camera
                if hat & 1:
                    robot.adjust_height(-45.0 * dt)
                if hat & 4:
                    robot.adjust_height(+45.0 * dt)
                if hat & 8:
                    if renderer.cam.mode != CAM_ORBIT and not (prev_hat & 8):
                        renderer.cam.mode = CAM_ORBIT
                    renderer.cam.adjust_orbit(-1.8 * dt)
                if hat & 2:
                    if renderer.cam.mode != CAM_ORBIT and not (prev_hat & 2):
                        renderer.cam.mode = CAM_ORBIT
                    renderer.cam.adjust_orbit(+1.8 * dt)

                if csc_held:
                    robot.joy_fwd = robot.joy_turn = robot.joy_strafe = robot.joy_pitch = robot.joy_roll = 0.0
                else:
                    robot.joy_fwd = -ly
                    if strafe_mode:
                        robot.joy_strafe = lx
                        robot.joy_turn = 0.0
                    else:
                        robot.joy_turn = lx
                        robot.joy_strafe = 0.0
                    robot.joy_pitch = -ry
                    robot.joy_roll = rx

                sprint_held = ("A" in btns) and ("F" not in btns)

            # -----------------------------------------------------------------
            # Step 3D Robot Physics, COG Stability, World, Particles, & Camera
            # -----------------------------------------------------------------
            robot.update(dt, world, sprint_held=sprint_held)
            world.update(dt, robot.world_x, robot.world_y, robot.ground_z)
            renderer.cam.update(dt, robot)

            for fx, fy, fz, _leg_idx, is_run in robot.touchdown_events:
                world.spawn_footprint(fx, fy, fz, is_run=is_run)
                if is_run:
                    world.spawn_dust(fx, fy, fz, count=2, burst=0.85, col=(255, 210, 130))

            if robot.just_landed_jump:
                sfx.play_tick(0)
                world.spawn_dust(robot.world_x, robot.world_y, robot.ground_z, count=8, burst=1.25)

            if world.gate_event:
                sfx.play_bound()
                show_toast(f"GATE CLEARED: {world.gate_event} ({world.gates_cleared}/{len(world.gates)})", 2.2)

            # -----------------------------------------------------------------
            # Render 3D Scene + Translucent HUD + Dance Studio Timeline
            # -----------------------------------------------------------------
            renderer.render_scene(robot, world)

            rem_toast = toast_until - now
            toast_alpha = min(1.0, max(0.0, rem_toast * 2.0)) if rem_toast > 0.0 else 0.0
            hud.render(
                robot=robot,
                world=world,
                cam=renderer.cam,
                fps=fps_smooth,
                strafe_mode=strafe_mode,
                csc_progress=csc_progress,
                toast_text=toast_text if rem_toast > 0.0 else "",
                toast_alpha=toast_alpha,
                sequencer=sequencer,
            )

            gfx.present()

            prev_btns = btns
            prev_hat = hat

            frame_dur = time.time() - now
            if frame_dur < 0.0155:
                time.sleep(0.0155 - frame_dur)

    finally:
        hud.clear_cache()
        if joy:
            sdl.SDL_JoystickClose(joy)
        sfx.close()
        gfx.close()


if __name__ == "__main__":
    main()

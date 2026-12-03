#!/usr/bin/env python3
"""AskalBot 3D Quadruped Simulator — Standalone Anbernic RG35XX H Application.

Full 3D explorable robotics test park + exact 3DOF 4-bar parallel linkage AskalBot
with Walk (4-beat), Trot (2-beat), Run/Sprint, Jump/Hop, Car-Turn, Crab Strafe,
True 3D Body Pitch & Roll, DJI CSC 1.5s Arm/Disarm, and multi-camera views.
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
    robot = SimRobot(preset_idx=0)
    renderer = Renderer3D(gfx)
    hud = SimHud(gfx, battery)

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

    toast_text = "ASKALBOT 3D SIM — READY!"
    toast_until = time.time() + 2.2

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

            # -----------------------------------------------------------------
            # DJI-Style Dual-Stick CSC Arm / Disarm (Both Sticks Down-In 1.5s)
            # -----------------------------------------------------------------
            csc_held = (lx > 0.65 and ly > 0.65 and rx < -0.65 and ry > 0.65)
            csc_progress = 0.0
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

            # -----------------------------------------------------------------
            # Mode & Action Buttons (Exact AskalBot Controller Parity + Sim Actions)
            # -----------------------------------------------------------------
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

            # B = Jump / Hop!
            if "B" in just_pressed:
                if robot.trigger_jump():
                    sfx.play_tick(3)
                    world.spawn_dust(robot.world_x, robot.world_y, robot.ground_z, count=5, burst=1.1)

            # Y or L3 = Toggle Left-Stick TURN <-> STRAFE
            if "Y" in just_pressed or "L3" in just_pressed:
                strafe_mode = not strafe_mode
                sfx.play_tick(2 if strafe_mode else 1)
                show_toast("L-STICK: CRAB STRAFE" if strafe_mode else "L-STICK: CAR-TURN")

            # SELECT = Cycle Camera View
            if "SELECT" in just_pressed:
                renderer.cam.cycle_mode()
                sfx.play_tick(2)
                show_toast(f"CAMERA: {CAM_NAMES[renderer.cam.mode]}")

            # R3 = Cycle Swing Curve (0..4)
            if "R3" in just_pressed:
                robot.cycle_swing_curve()
                sfx.play_tick(2)
                show_toast(f"CURVE: {CURVE_NAMES[robot.swing_curve]}")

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

            # X = E-Stop (tap -> STAND freeze; hold 1.2s -> Hard Disarm)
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

            # D-Pad: Left/Right orbits camera in ORBIT mode (or switches orbit); Up/Down adjusts Stand Height!
            if hat & 1:  # Up -> raise body (more negative initZ)
                robot.adjust_height(-45.0 * dt)
            if hat & 4:  # Down -> lower body (less negative initZ)
                robot.adjust_height(+45.0 * dt)
            if hat & 8:  # Left
                if renderer.cam.mode != CAM_ORBIT and not (prev_hat & 8):
                    renderer.cam.mode = CAM_ORBIT
                renderer.cam.adjust_orbit(-1.8 * dt)
            if hat & 2:  # Right
                if renderer.cam.mode != CAM_ORBIT and not (prev_hat & 2):
                    renderer.cam.mode = CAM_ORBIT
                renderer.cam.adjust_orbit(+1.8 * dt)

            # -----------------------------------------------------------------
            # Feed Analog Sticks into SimRobot (masked while holding CSC)
            # -----------------------------------------------------------------
            if csc_held:
                robot.joy_fwd = 0.0
                robot.joy_turn = 0.0
                robot.joy_strafe = 0.0
                robot.joy_pitch = 0.0
                robot.joy_roll = 0.0
            else:
                robot.joy_fwd = -ly
                if strafe_mode:
                    robot.joy_strafe = lx
                    robot.joy_turn = 0.0
                else:
                    robot.joy_turn = lx
                    robot.joy_strafe = 0.0
                # Right stick: Up (-ry) = Pitch Up (+), Right (+rx) = Roll Right (+)
                robot.joy_pitch = -ry
                robot.joy_roll = rx

            sprint_held = "A" in btns

            # -----------------------------------------------------------------
            # Step 3D Robot Physics, World, Particles, & Camera
            # -----------------------------------------------------------------
            robot.update(dt, world, sprint_held=sprint_held)
            world.update(dt, robot.world_x, robot.world_y, robot.ground_z)
            renderer.cam.update(dt, robot)

            # Spawn footprints & dust on touchdown / jump landing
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
            # Render 3D Scene + Translucent HUD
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
            )

            gfx.present()

            prev_btns = btns
            prev_hat = hat

            # Gentle cap around ~60 FPS to keep thermals & battery cool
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

"""Exact 3DOF + 4-bar parallel linkage kinematics, gait engine, and locomotion physics."""

import math

from askal_ui.constants import eval_swing_curve

# Robot operating modes (matches ESP32-S3 RobotMode + extra RUN & DANCE modes for sim)
MODE_DISARMED = 0
MODE_STAND = 1
MODE_WALK = 2
MODE_TROT = 3
MODE_SLEEP = 4
MODE_RUN = 5
MODE_DANCE = 6

MODE_NAMES = {
    MODE_DISARMED: "DISARMED",
    MODE_STAND: "STAND",
    MODE_WALK: "WALK 4B",
    MODE_TROT: "TROT 2B",
    MODE_SLEEP: "SLEEP",
    MODE_RUN: "RUN!",
    MODE_DANCE: "DANCE",
}

# Battery / COG Mount Presets (body-frame offset in mm: +X=Fwd, +Y=Left, +Z=Up)
# Default 0 = BTM-CTR: matches the user's MG90S Mini with bottom-mounted centered battery!
COG_MOUNTS = [
    {"name": "BTM-CTR", "label": "Bottom Battery (Center COG)", "cog": (0.0, 0.0, -18.0), "bat_pos": (0.0, 0.0, -0.95)},
    {"name": "REAR-BAT", "label": "Rear Battery (Tail-Heavy)", "cog": (-28.0, 0.0, 4.0), "bat_pos": (-0.98, 0.0, 0.10)},
    {"name": "FRT-BAT", "label": "Front Battery (Nose-Heavy)", "cog": (28.0, 0.0, 4.0), "bat_pos": (0.85, 0.0, 0.15)},
    {"name": "TOP-BAT", "label": "Top Battery (High COG)", "cog": (0.0, 0.0, 24.0), "bat_pos": (0.0, 0.0, 1.05)},
]

# Phase offsets (FL=0, FR=1, RL=2, RR=3)
WALK_PHASE_OFFSET = (0.00, 0.50, 0.75, 0.25)
TROT_PHASE_OFFSET = (0.00, 0.50, 0.50, 0.00)
# Gallop / fast bounding trot offsets for RUN mode
RUN_PHASE_OFFSET = (0.00, 0.14, 0.50, 0.64)

ROBOT_PRESETS = [
    {
        "name": "MG996R",
        "label": "MG996R Full",
        "bodyL": 243.0,
        "bodyW": 133.2,
        "bodyH": 56.0,
        "coxa": 26.53,
        "femur": 80.0,
        "tibia": 88.0,
        "horn": 26.0,
        "rod": 100.0,
        "cowbell": 45.1,
        "s2x": 20.0,
        "s2y": 20.0,
        "initX": 15.0,
        "initY": 26.53,
        "initZ": -95.0,
        "minZ": -132.0,
        "maxZ": -55.0,
        "stride": 64.0,
        "stepH": 28.0,
        "sleep": (90.0, 22.0, 14.0),
    },
    {
        "name": "MG90S",
        "label": "MG90S Mini",
        "bodyL": 147.0,
        "bodyW": 119.2,
        "bodyH": 42.0,
        "coxa": 12.23,
        "femur": 50.0,
        "tibia": 66.8,
        "horn": 22.0,
        "rod": 61.7,
        "cowbell": 32.7,
        "s2x": 10.3,
        "s2y": 11.7,
        "initX": 5.0,
        "initY": 12.23,
        "initZ": -80.0,
        "minZ": -102.0,
        "maxZ": -48.0,
        "stride": 46.0,
        "stepH": 22.0,
        "sleep": (90.0, 22.0, 14.0),
    },
]


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def solve_leg_ik(p, foot_x, foot_y, knee_forward=True, horn_side_positive=True):
    """Exact Python port of Kinematics::solveLegIK (4-bar parallel linkage)."""
    femur = p["femur"]
    tibia = p["tibia"]
    cowbell = p["cowbell"]
    horn = p["horn"]
    rod = p["rod"]
    s2x = p["s2x"]
    s2y = p["s2y"]

    d_foot = math.hypot(foot_x, foot_y)
    if d_foot < 1.0:
        foot_y = -80.0
        d_foot = 80.0

    min_reach = abs(femur - tibia) + 0.5
    max_reach = (femur + tibia) - 0.5
    if d_foot > max_reach or d_foot < min_reach:
        clamped = _clamp(d_foot, min_reach, max_reach)
        sc = clamped / d_foot
        foot_x *= sc
        foot_y *= sc
        d_foot = clamped

    alpha = math.atan2(foot_y, foot_x)
    cos_beta = _clamp(
        (femur * femur + d_foot * d_foot - tibia * tibia) / (2.0 * femur * d_foot),
        -1.0,
        1.0,
    )
    beta = math.acos(cos_beta)
    theta_f = (alpha + beta) if knee_forward else (alpha - beta)

    kx = femur * math.cos(theta_f)
    ky = femur * math.sin(theta_f)
    theta_t = math.atan2(foot_y - ky, foot_x - kx)

    cx = kx - cowbell * math.cos(theta_t)
    cy = ky - cowbell * math.sin(theta_t)

    dx = cx - s2x
    dy = cy - s2y
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return 0.0, 0.0, False

    min_rod = abs(rod - horn) + 0.5
    max_rod = (horn + rod) - 0.5
    dist = _clamp(dist, min_rod, max_rod)

    gamma = math.atan2(dy, dx)
    cos_phi = _clamp(
        (horn * horn + dist * dist - rod * rod) / (2.0 * horn * dist),
        -1.0,
        1.0,
    )
    phi = math.acos(cos_phi)
    theta_h = (gamma + phi) if horn_side_positive else (gamma - phi)

    return math.degrees(theta_f), math.degrees(theta_h), True


def calculate_ik(p, x, y, z):
    """Exact Python port of Kinematics::calculateIK (3DOF + 4-bar parallel linkage)."""
    coxa = p["coxa"]
    l_yz = math.hypot(y, z)
    l_p = math.sqrt(max(1.0, l_yz * l_yz - coxa * coxa))
    alpha_coxa = math.atan2(y, -z)
    beta_coxa = math.atan2(coxa, l_p)
    coxa_deg_rel = math.degrees(alpha_coxa - beta_coxa)

    bot_deg, top_deg, ok = solve_leg_ik(p, -x, -l_p, True, True)
    if not ok:
        return 90.0, 90.0, 90.0, False
    return 90.0 + coxa_deg_rel, 180.0 + bot_deg, 45.0 + top_deg, True


def solve_4bar_fk_2d(p, femur_deg, tibia_deg):
    """2D Forward Kinematics of the 4-bar linkage in the leg plane (u=-x, v=up).

    Returns (s1, s2, horn_tip, knee, cowbell, foot) as 2D tuples (u, v).
    """
    femur = p["femur"]
    tibia = p["tibia"]
    cowbell = p["cowbell"]
    horn = p["horn"]
    rod = p["rod"]
    s2x = p["s2x"]
    s2y = p["s2y"]

    theta_f = math.radians(femur_deg - 180.0)
    theta_h = math.radians(tibia_deg - 45.0)

    kx = femur * math.cos(theta_f)
    ky = femur * math.sin(theta_f)

    hx = s2x + horn * math.cos(theta_h)
    hy = s2y + horn * math.sin(theta_h)

    dx = hx - kx
    dy = hy - ky
    dist = math.hypot(dx, dy)
    if dist < 1e-4:
        dist = 1e-4

    # Clamp circle-circle distance softly so FK never produces NaN during sleep/slewing
    min_d = abs(cowbell - rod) + 0.1
    max_d = (cowbell + rod) - 0.1
    d_eff = _clamp(dist, min_d, max_d)

    a = (cowbell * cowbell - rod * rod + d_eff * d_eff) / (2.0 * d_eff)
    h_sq = max(0.0, cowbell * cowbell - a * a)
    h = math.sqrt(h_sq)

    ux = dx / dist
    uy = dy / dist
    mx = kx + a * ux
    my = ky + a * uy

    # Unique physical cowbell branch matching solve_leg_ik (negative cross product with K->H)
    cx = mx + h * uy
    cy = my - h * ux

    # Foot lies directly opposite cowbell across the knee along the tibia
    ck_x = cx - kx
    ck_y = cy - ky
    ck_len = max(1e-4, math.hypot(ck_x, ck_y))
    scale = tibia / ck_len
    fx = kx - ck_x * scale
    fy = ky - ck_y * scale

    return (0.0, 0.0), (s2x, s2y), (hx, hy), (kx, ky), (cx, cy), (fx, fy)


class SimRobot:
    """Full 3D simulated AskalBot quadruped with real-robot gait, 4-bar FK, & world physics."""

    def __init__(self, preset_idx=0):
        self.preset_idx = preset_idx % len(ROBOT_PRESETS)
        self.cfg = dict(ROBOT_PRESETS[self.preset_idx])

        # World pose (mm, radians; +X=Fwd, +Y=Left, +Z=Up)
        self.world_x = 0.0
        self.world_y = 0.0
        self.world_z = -self.cfg["initZ"]
        self.yaw = 0.0
        self.vx = 0.0
        self.vy = 0.0
        self.vz = 0.0
        self.speed_mm_s = 0.0

        # Ground & jump physics
        self.ground_z = 0.0
        self.terrain_pitch = 0.0
        self.terrain_roll = 0.0
        self.airborne = False
        self.jump_z = 0.0
        self.jump_vz = 0.0
        self.landing_squash = 0.0
        self.run_pitch_bob = 0.0

        # Mode & Arming state (start ARMED & STANDING for immediate playability; CSC toggles anytime!)
        self.armed = True
        self.mode = MODE_STAND
        self.last_gait = MODE_TROT
        self.walking_active = False
        self.running_active = False

        # Gait & Attitude params (matching firmware defaults)
        self.init_x = self.cfg["initX"]
        self.init_y = self.cfg["initY"]
        self.init_z = self.cfg["initZ"]
        self.stride_len = self.cfg["stride"]
        self.step_height = self.cfg["stepH"]
        self.servo_speed = 380.0
        self.swing_time_ms = 175.0
        self.trot_swing_duty = 0.36
        self.swing_curve = 4  # Cycloid (Spot)
        self.input_ease = 0.35
        self.gait_phase = 0.0

        # Raw & smoothed inputs
        self.joy_fwd = 0.0
        self.joy_turn = 0.0
        self.joy_strafe = 0.0
        self.joy_pitch = 0.0
        self.joy_roll = 0.0
        self.smooth_fwd = 0.0
        self.smooth_turn = 0.0
        self.smooth_strafe = 0.0
        self.smooth_pitch = 0.0
        self.smooth_roll = 0.0

        # Smooth visual body attitude (radians)
        self.vis_pitch = 0.0
        self.vis_roll = 0.0
        self.vis_body_z_rel = -self.init_z  # Height of torso center above ground

        # Center-of-Gravity (COG) & Static Stability Physics
        self.cog_mount_idx = 0  # Default: BTM-CTR (Bottom-mounted centered battery!)
        self.auto_cog_balance = True
        self.auto_shift_x = 0.0
        self.auto_shift_y = 0.0
        self.tip_pitch = 0.0
        self.tip_roll = 0.0
        self.cog_world = (0.0, 0.0, -self.init_z - 18.0)
        self.cog_ground = (0.0, 0.0, 0.0)
        self.support_poly = []  # CCW world-space planted feet [(x, y, z), ...]
        self.cog_margin_mm = 40.0
        self.cog_stable = True

        # Dance Studio pose override (live posing or keyframe playback)
        self.dance_mode = False
        self.dance_pose = {
            "pitch": 0.0,
            "roll": 0.0,
            "yaw": 0.0,
            "shift_x": 0.0,
            "shift_y": 0.0,
            "z_off": 0.0,
            "lifts": [0.0, 0.0, 0.0, 0.0],
            "foot_x": [0.0, 0.0, 0.0, 0.0],
            "foot_y": [0.0, 0.0, 0.0, 0.0],
        }
        self._smooth_lifts = [0.0, 0.0, 0.0, 0.0]
        self._smooth_foot_x = [0.0, 0.0, 0.0, 0.0]
        self._smooth_foot_y = [0.0, 0.0, 0.0, 0.0]
        self._smooth_shift_x = 0.0
        self._smooth_shift_y = 0.0
        self._smooth_z_off = 0.0
        self._smooth_yaw = 0.0

        # 4 legs x 3 joints [coxa, femur, tibia]
        self.target_angles = [[90.0, 90.0, 90.0] for _ in range(4)]
        self.current_angles = [[90.0, 90.0, 90.0] for _ in range(4)]
        self.leg_in_swing = [False, False, False, False]
        self.prev_in_swing = [False, False, False, False]

        # Cached 3D world joints for renderer & footprint detection
        # Each leg dict: hip, shoulder, s2, horn_tip, knee, cowbell, foot, in_swing
        self.world_legs = [None, None, None, None]
        self.body_matrix = None  # ((ux,uy,uz), (vx,vy,vz), (wx,wy,wz), (ox,oy,oz))

        # Events emitted during step (for audio & particles)
        self.touchdown_events = []  # [(wx, wy, wz, leg_idx, is_run), ...]
        self.just_landed_jump = False

        self._snap_pose_to_stand()

    def _snap_pose_to_stand(self):
        for i in range(4):
            c, f, t, ok = calculate_ik(self.cfg, self.init_x, self.init_y, self.init_z)
            if ok:
                self.target_angles[i] = [c, f, t]
                self.current_angles[i] = [c, f, t]
        self.vis_body_z_rel = -self.init_z
        self.world_z = self.ground_z + self.vis_body_z_rel
        self._update_world_skeleton()

    def switch_preset(self):
        self.preset_idx = (self.preset_idx + 1) % len(ROBOT_PRESETS)
        self.cfg = dict(ROBOT_PRESETS[self.preset_idx])
        self.init_x = self.cfg["initX"]
        self.init_y = self.cfg["initY"]
        self.init_z = self.cfg["initZ"]
        self.stride_len = self.cfg["stride"]
        self.step_height = self.cfg["stepH"]
        self._snap_pose_to_stand()

    def reset_position(self):
        self.world_x = 0.0
        self.world_y = 0.0
        self.yaw = 0.0
        self.jump_z = 0.0
        self.jump_vz = 0.0
        self.airborne = False
        self.landing_squash = 0.0
        if not self.armed:
            self.arm()
        self.mode = MODE_STAND

    def arm(self):
        self.armed = True
        self.mode = MODE_SLEEP  # Option 2 safety parity: energizes into SLEEP, ready for R2:STAND or move!

    def disarm(self):
        self.armed = False
        self.mode = MODE_DISARMED
        self.walking_active = False
        self.running_active = False

    def trigger_jump(self):
        if not self.armed or self.mode in (MODE_SLEEP, MODE_DISARMED) or self.airborne:
            return False
        self.airborne = True
        self.jump_vz = 1550.0 if self.cfg["name"] == "MG996R" else 1350.0
        self.landing_squash = 14.0
        return True

    def adjust_height(self, delta_mm):
        self.init_z = _clamp(self.init_z + delta_mm, self.cfg["minZ"], self.cfg["maxZ"])

    def cycle_swing_curve(self):
        self.swing_curve = (self.swing_curve + 1) % 5

    def cycle_cog_mount(self):
        self.cog_mount_idx = (self.cog_mount_idx + 1) % len(COG_MOUNTS)
        return COG_MOUNTS[self.cog_mount_idx]

    def toggle_auto_cog(self):
        self.auto_cog_balance = not self.auto_cog_balance
        return self.auto_cog_balance

    @property
    def cog_mount(self):
        return COG_MOUNTS[self.cog_mount_idx]

    def set_dance_mode(self, enabled):
        self.dance_mode = bool(enabled)
        if self.dance_mode:
            if not self.armed:
                self.armed = True
            self.mode = MODE_DANCE
            self.walking_active = False
            self.running_active = False
        else:
            if self.mode == MODE_DANCE:
                self.mode = MODE_STAND
            self.dance_pose["lifts"] = [0.0, 0.0, 0.0, 0.0]
            self.dance_pose["shift_x"] = 0.0
            self.dance_pose["shift_y"] = 0.0
            self.dance_pose["z_off"] = 0.0

    def set_mode(self, new_mode):
        if not self.armed:
            if new_mode == MODE_DISARMED:
                self.mode = MODE_DISARMED
            return False
        self.mode = new_mode
        if new_mode in (MODE_WALK, MODE_TROT):
            self.last_gait = new_mode
        return True

    def update(self, dt, world, sprint_held=False):
        """Step gait engine, 4-bar IK, speed-limited servo slewing, & 3D world locomotion."""
        dt = _clamp(dt, 0.001, 0.05)
        self.touchdown_events.clear()
        self.just_landed_jump = False

        # 1. Input easing (matches GaitEngine::applyInputEasing)
        ease_alpha = 1.0 - _clamp(self.input_ease, 0.0, 1.0) * 0.85
        # Scale alpha for variable dt (tuned around 50 Hz baseline)
        step_alpha = 1.0 - ((1.0 - ease_alpha) ** (dt * 50.0))
        self.smooth_fwd += (self.joy_fwd - self.smooth_fwd) * step_alpha
        self.smooth_turn += (self.joy_turn - self.smooth_turn) * step_alpha
        self.smooth_strafe += (self.joy_strafe - self.smooth_strafe) * step_alpha
        self.smooth_pitch += (self.joy_pitch - self.smooth_pitch) * step_alpha
        self.smooth_roll += (self.joy_roll - self.smooth_roll) * step_alpha

        if abs(self.smooth_fwd) < 0.006 and abs(self.joy_fwd) < 0.006:
            self.smooth_fwd = 0.0
        if abs(self.smooth_turn) < 0.006 and abs(self.joy_turn) < 0.006:
            self.smooth_turn = 0.0
        if abs(self.smooth_strafe) < 0.006 and abs(self.joy_strafe) < 0.006:
            self.smooth_strafe = 0.0
        if abs(self.smooth_pitch) < 0.006 and abs(self.joy_pitch) < 0.006:
            self.smooth_pitch = 0.0
        if abs(self.smooth_roll) < 0.006 and abs(self.joy_roll) < 0.006:
            self.smooth_roll = 0.0

        move_mag = min(1.0, math.sqrt(
            self.smooth_fwd * self.smooth_fwd
            + self.smooth_turn * self.smooth_turn
            + self.smooth_strafe * self.smooth_strafe
        ))

        # Auto-stand if user moves stick while armed in SLEEP? Keep parity with real robot:
        # Real robot stays in SLEEP until user presses R2/L1/L2, which feels authentic!

        # 2. Jump & gravity physics
        if self.airborne:
            self.jump_vz -= 6200.0 * dt
            self.jump_z += self.jump_vz * dt
            if self.jump_z <= 0.0:
                self.jump_z = 0.0
                self.jump_vz = 0.0
                self.airborne = False
                self.landing_squash = 18.0
                self.just_landed_jump = True
        self.landing_squash *= max(0.0, 1.0 - 11.0 * dt)

        # 3. Determine active gait & servo target angles
        self.prev_in_swing = list(self.leg_in_swing)
        self.running_active = False

        if not self.armed or self.mode == MODE_DISARMED:
            self.walking_active = False
            self.leg_in_swing = [False, False, False, False]
            # Limp folded posture on the floor
            sc, sf, st = self.cfg["sleep"]
            for i in range(4):
                self.target_angles[i] = [sc, sf - 4.0, st]
            target_pitch = 0.0
            target_roll = 0.0
            target_body_z = self.cfg["bodyH"] * 0.56
        elif self.mode == MODE_SLEEP:
            self.walking_active = False
            self.leg_in_swing = [False, False, False, False]
            sc, sf, st = self.cfg["sleep"]
            for i in range(4):
                self.target_angles[i] = [sc, sf, st]
            target_pitch = 0.0
            target_roll = 0.0
            target_body_z = self.cfg["bodyH"] * 0.62
        elif self.dance_mode or self.mode == MODE_DANCE:
            # Dance Studio Mode: Full body 6-DOF posing + individual paw lifts + AUTO-COG balance!
            self.walking_active = False
            self.running_active = False
            dp = self.dance_pose
            p_alpha = min(1.0, 14.0 * dt)
            self._smooth_shift_x += (dp.get("shift_x", 0.0) - self._smooth_shift_x) * p_alpha
            self._smooth_shift_y += (dp.get("shift_y", 0.0) - self._smooth_shift_y) * p_alpha
            self._smooth_z_off += (dp.get("z_off", 0.0) - self._smooth_z_off) * p_alpha
            self._smooth_yaw += (dp.get("yaw", 0.0) - self._smooth_yaw) * p_alpha
            fx_list = dp.get("foot_x", (0.0, 0.0, 0.0, 0.0))
            fy_list = dp.get("foot_y", (0.0, 0.0, 0.0, 0.0))
            lf_list = dp.get("lifts", (0.0, 0.0, 0.0, 0.0))
            for i in range(4):
                self._smooth_lifts[i] += (lf_list[i] - self._smooth_lifts[i]) * p_alpha
                self._smooth_foot_x[i] += (fx_list[i] - self._smooth_foot_x[i]) * p_alpha
                self._smooth_foot_y[i] += (fy_list[i] - self._smooth_foot_y[i]) * p_alpha
                self.leg_in_swing[i] = (self._smooth_lifts[i] > 3.5)

            # Optional AUTO-COG Balance Shift when 1 paw is lifted (shifts body toward 3 planted feet!)
            des_auto_x, des_auto_y = 0.0, 0.0
            if self.auto_cog_balance:
                planted_idx = [i for i in range(4) if not self.leg_in_swing[i]]
                if len(planted_idx) == 3:
                    hl = self.cfg["bodyL"] * 0.5
                    hw = self.cfg["bodyW"] * 0.5
                    cog_bx, cog_by, _ = self.cog_mount["cog"]
                    scale_cog = 1.0 if self.cfg["name"] == "MG996R" else 0.72
                    tri_x = sum((hl if i in (0, 1) else -hl) for i in planted_idx) / 3.0
                    tri_y = sum((hw if i in (0, 2) else -hw) for i in planted_idx) / 3.0
                    des_auto_x = _clamp((tri_x - cog_bx * scale_cog) * 0.65, -24.0, 24.0)
                    des_auto_y = _clamp((tri_y - cog_by * scale_cog) * 0.65, -22.0, 22.0)
            self.auto_shift_x += (des_auto_x - self.auto_shift_x) * min(1.0, 8.0 * dt)
            self.auto_shift_y += (des_auto_y - self.auto_shift_y) * min(1.0, 8.0 * dt)

            pitch_rad = math.radians(_clamp(dp.get("pitch", 0.0), -20.0, 20.0))
            roll_rad = math.radians(_clamp(dp.get("roll", 0.0), -20.0, 20.0))
            yaw_rad = math.radians(_clamp(self._smooth_yaw, -22.0, 22.0))
            target_pitch = pitch_rad
            target_roll = roll_rad
            if self.dance_mode:
                self.yaw = yaw_rad

            eff_init_z = _clamp(self.init_z + self._smooth_z_off, self.cfg["minZ"], self.cfg["maxZ"])
            target_body_z = -eff_init_z

            half_l = self.cfg["bodyL"] * 0.5
            half_w = self.cfg["bodyW"] * 0.5
            cy, sy = math.cos(-yaw_rad), math.sin(-yaw_rad)
            cp, sp = math.cos(pitch_rad), math.sin(pitch_rad)
            cr, sr = math.cos(-roll_rad), math.sin(-roll_rad)
            tot_sx = self._smooth_shift_x + self.auto_shift_x
            tot_sy = self._smooth_shift_y + self.auto_shift_y

            for i in range(4):
                is_front = i in (0, 1)
                is_left = i in (0, 2)
                front_sign = 1.0 if is_front else -1.0
                left_sign = 1.0 if is_left else -1.0

                # Shift body by (+tot_sx, +tot_sy) -> feet move (-tot_sx, -tot_sy) in body frame!
                fx_w = front_sign * half_l + self.init_x - tot_sx
                fy_w = left_sign * (half_w + self.init_y) - tot_sy
                fz_w = eff_init_z

                # Inverse rotation: Rx(-roll) * Ry(+pitch) * Rz(-yaw)
                x0 = fx_w * cy - fy_w * sy
                y0 = fx_w * sy + fy_w * cy
                z0 = fz_w

                x1 = x0 * cp + z0 * sp
                y1 = y0
                z1 = -x0 * sp + z0 * cp
                x2 = x1
                y2 = y1 * cr - z1 * sr
                z2 = y1 * sr + z1 * cr

                leg_x = x2 - front_sign * half_l
                leg_y = (y2 - left_sign * half_w) * left_sign
                leg_z = z2

                # Apply individual 3D foot slide + skim/paw lift!
                lift = self._smooth_lifts[i]
                sfx = self._smooth_foot_x[i]
                sfy = self._smooth_foot_y[i]
                has_xy = abs(sfx) > 0.25 or abs(sfy) > 0.25
                if lift > 0.2 or has_xy:
                    leg_x += sfx
                    leg_y += sfy * left_sign
                    leg_z += lift
                    if not has_xy and lift > 22.0:
                        leg_x += (lift * 0.55) if is_front else (-lift * 0.35)

                leg_y = _clamp(leg_y, -35.0, 55.0)
                leg_z = _clamp(leg_z, -135.0, -25.0)
                c, f, t, ok = calculate_ik(self.cfg, leg_x, leg_y, leg_z)
                if ok:
                    self.target_angles[i] = [c, f, t]

            decay = max(0.0, 1.0 - 14.0 * dt)
            self.vx *= decay
            self.vy *= decay
        else:
            # Armed active mode (STAND / WALK / TROT / RUN)
            gait_allowed = self.mode in (MODE_STAND, MODE_WALK, MODE_TROT, MODE_RUN)
            self.walking_active = gait_allowed and (move_mag > 0.06) and (not self.airborne)
            self.running_active = self.walking_active and sprint_held

            active_gait = self.mode if self.mode in (MODE_WALK, MODE_TROT) else self.last_gait
            if self.running_active:
                is_run = True
                is_trot = False
                phase_offsets = RUN_PHASE_OFFSET
                max_swing_duty = 0.44
            elif active_gait == MODE_TROT:
                is_run = False
                is_trot = True
                phase_offsets = TROT_PHASE_OFFSET
                max_swing_duty = self.trot_swing_duty
            else:
                is_run = False
                is_trot = False
                phase_offsets = WALK_PHASE_OFFSET
                max_swing_duty = 0.25

            swing_duty = max_swing_duty
            cycle_hz = 0.0
            eff_stride = self.stride_len * (1.55 if is_run else 1.0)
            eff_step_h = self.step_height * (1.35 if is_run else 1.0)

            if self.walking_active:
                speed_factor = _clamp(self.servo_speed / 300.0, 0.25, 2.5)
                cmd_factor = _clamp(move_mag, 0.25, 1.0)
                base_hz = 2.15 if is_run else (1.35 if is_trot else 0.90)
                cycle_hz = base_hz * speed_factor * cmd_factor
                swing_time_sec = _clamp(self.swing_time_ms, 80.0, 450.0) / 1000.0
                if is_run:
                    swing_time_sec *= 0.72
                swing_duty = _clamp(swing_time_sec * cycle_hz, 0.08, max_swing_duty)

                self.gait_phase = (self.gait_phase + cycle_hz * dt) % 1.0
            else:
                self.gait_phase = 0.0

            # Dynamic galloping pitch bob when sprinting!
            if self.running_active:
                self.run_pitch_bob = math.sin(self.gait_phase * 2.0 * math.pi) * math.radians(6.5) * move_mag
            else:
                self.run_pitch_bob *= max(0.0, 1.0 - 12.0 * dt)

            pitch_rad = math.radians(self.smooth_pitch * 16.0) + self.run_pitch_bob
            roll_rad = math.radians(self.smooth_roll * 16.0)
            target_pitch = pitch_rad
            target_roll = roll_rad

            # Effective standing height with subtle crouch when running & landing squash
            eff_init_z = self.init_z + self.landing_squash + (7.0 if self.running_active else 0.0)
            eff_init_z = _clamp(eff_init_z, self.cfg["minZ"], self.cfg["maxZ"])
            target_body_z = -eff_init_z

            half_l = self.cfg["bodyL"] * 0.5
            half_w = self.cfg["bodyW"] * 0.5
            cp = math.cos(pitch_rad)
            sp = math.sin(pitch_rad)
            cr = math.cos(-roll_rad)
            sr = math.sin(-roll_rad)

            for i in range(4):
                is_front = i in (0, 1)
                is_left = i in (0, 2)
                front_sign = 1.0 if is_front else -1.0
                left_sign = 1.0 if is_left else -1.0

                fx_w = front_sign * half_l + self.init_x
                fy_w = left_sign * (half_w + self.init_y)
                fz_w = eff_init_z

                # True 3D Inverse Body Rotation: Rx(-roll) * Ry(+pitch)
                x1 = fx_w * cp + fz_w * sp
                y1 = fy_w
                z1 = -fx_w * sp + fz_w * cp

                x2 = x1
                y2 = y1 * cr - z1 * sr
                z2 = y1 * sr + z1 * cr

                leg_x = x2 - front_sign * half_l
                leg_y = (y2 - left_sign * half_w) * left_sign
                leg_z = z2

                if self.airborne:
                    # Tuck legs neatly while airborne!
                    self.leg_in_swing[i] = True
                    tuck = min(24.0, max(0.0, self.jump_z * 0.14))
                    leg_z += tuck
                    leg_x += (-12.0 if is_front else 12.0) * (tuck / 24.0)
                elif self.walking_active:
                    fwd_cmd = self.smooth_fwd
                    turn_cmd = self.smooth_turn
                    strafe_cmd = self.smooth_strafe

                    if abs(fwd_cmd) > 0.12:
                        abs_turn = _clamp(abs(turn_cmd), 0.0, 1.0)
                        is_inner = (turn_cmd > 0.0 and not is_left) or (turn_cmd < 0.0 and is_left)
                        side_scale = (fwd_cmd * (1.0 - abs_turn)) if is_inner else fwd_cmd
                    else:
                        side_scale = (turn_cmd * 0.75) if is_left else (-turn_cmd * 0.75)
                    side_scale = _clamp(side_scale, -1.0, 1.0)
                    half_stride_x = 0.5 * eff_stride * side_scale

                    world_right_sign = -1.0 if is_left else 1.0
                    ack_lat = front_sign * turn_cmd * abs(fwd_cmd) * 0.30
                    lat_scale = _clamp(strafe_cmd + ack_lat, -1.0, 1.0) * world_right_sign
                    half_stride_y = 0.5 * (eff_stride * 0.65) * lat_scale

                    leg_phase = (self.gait_phase + phase_offsets[i]) % 1.0
                    if leg_phase < swing_duty:
                        self.leg_in_swing[i] = True
                        s = leg_phase / swing_duty
                        s_horiz, z_arch = eval_swing_curve(self.swing_curve, s)
                        gait_x = -half_stride_x + (2.0 * half_stride_x) * s_horiz
                        gait_y = -half_stride_y + (2.0 * half_stride_y) * s_horiz
                        gait_z = eff_step_h * z_arch
                    else:
                        self.leg_in_swing[i] = False
                        s = (leg_phase - swing_duty) / max(1e-4, 1.0 - swing_duty)
                        gait_x = half_stride_x - (2.0 * half_stride_x) * s
                        gait_y = half_stride_y - (2.0 * half_stride_y) * s
                        gait_z = 0.0

                    leg_x += gait_x
                    leg_y += gait_y
                    leg_z += gait_z
                else:
                    self.leg_in_swing[i] = False

                leg_y = _clamp(leg_y, -35.0, 55.0)
                leg_z = _clamp(leg_z, -135.0, -42.0)

                c, f, t, ok = calculate_ik(self.cfg, leg_x, leg_y, leg_z)
                if ok:
                    self.target_angles[i] = [c, f, t]

            # 4. Integrate real-world locomotion velocity matching gait stride & cycle speed!
            if self.walking_active or self.airborne:
                # Forward speed proportional to stride * cycle_hz (with extra zip in RUN!)
                if self.walking_active:
                    lin_gain = 1.75 if self.running_active else (1.30 if is_trot else 1.05)
                    # Local forward & right velocities (mm/s)
                    v_fwd = self.smooth_fwd * eff_stride * cycle_hz * lin_gain
                    v_right = self.smooth_strafe * (eff_stride * 0.72) * cycle_hz * lin_gain
                    # Car-like yaw rate (turning right -> negative yaw)
                    yaw_rate = -self.smooth_turn * (1.85 if self.running_active else 1.45) * max(0.45, cycle_hz)
                    if self.smooth_fwd < -0.15:
                        # Reverse steering feels natural like a car
                        yaw_rate = -yaw_rate
                    self.yaw = (self.yaw + yaw_rate * dt + math.pi) % (2.0 * math.pi) - math.pi

                    cy = math.cos(self.yaw)
                    sy = math.sin(self.yaw)
                    # World +X = fwd*cos(yaw) + right*sin(yaw), +Y = fwd*sin(yaw) - right*cos(yaw)
                    self.vx = v_fwd * cy + v_right * sy
                    self.vy = v_fwd * sy - v_right * cy
                # Maintain horizontal momentum during a jump!
                new_x = self.world_x + self.vx * dt
                new_y = self.world_y + self.vy * dt
                self.world_x, self.world_y = world.resolve_collision(
                    self.world_x, self.world_y, new_x, new_y, self.cfg["bodyL"] * 0.52
                )
            else:
                decay = max(0.0, 1.0 - 14.0 * dt)
                self.vx *= decay
                self.vy *= decay

        # 5. Speed-limited servo slewing (exact parity with ServoDriver!)
        max_step = (self.servo_speed * (1.55 if self.running_active else 1.0)) * dt
        for i in range(4):
            for j in range(3):
                cur = self.current_angles[i][j]
                tgt = self.target_angles[i][j]
                diff = tgt - cur
                if abs(diff) <= max_step:
                    self.current_angles[i][j] = tgt
                else:
                    self.current_angles[i][j] = cur + (max_step if diff > 0.0 else -max_step)

        # 6. Terrain height & slope tracking (e.g., climbing the test ramp!)
        gz, slope_pitch, slope_roll = world.get_ground_info(self.world_x, self.world_y, self.yaw)
        g_alpha = min(1.0, 12.0 * dt)
        self.ground_z += (gz - self.ground_z) * g_alpha
        self.terrain_pitch += (slope_pitch - self.terrain_pitch) * g_alpha
        self.terrain_roll += (slope_roll - self.terrain_roll) * g_alpha

        b_alpha = min(1.0, 11.0 * dt)
        self.vis_pitch += (target_pitch - self.vis_pitch) * b_alpha
        self.vis_roll += (target_roll - self.vis_roll) * b_alpha
        self.vis_body_z_rel += (target_body_z - self.vis_body_z_rel) * b_alpha

        self.world_z = self.ground_z + self.vis_body_z_rel + self.jump_z
        self.speed_mm_s = math.hypot(self.vx, self.vy)

        # 7. Compute 3D world skeleton via exact 4-bar FK
        self._update_world_skeleton()

        # 8. Evaluate live Center-of-Gravity (COG) stability & physical tipping torque!
        self._update_cog_physics(dt)

        # 9. Detect foot touchdown events for footprints & dust particles
        for i in range(4):
            if self.prev_in_swing[i] and not self.leg_in_swing[i] and self.armed:
                fx, fy, fz = self.world_legs[i]["foot"]
                self.touchdown_events.append((fx, fy, self.ground_z, i, self.running_active))

    def _update_cog_physics(self, dt):
        """Project body COG onto the live support polygon and compute realistic tipping tilt."""
        scale = 1.0 if self.cfg["name"] == "MG996R" else 0.72
        cbx, cby, cbz = self.cog_mount["cog"]
        self.cog_world = self.body_point_to_world(cbx * scale, cby * scale, cbz * scale)
        gx, gy = self.cog_world[0], self.cog_world[1]
        self.cog_ground = (gx, gy, self.ground_z + 2.5)

        planted = [leg["foot"] for leg in self.world_legs if not leg["in_swing"]]
        if len(planted) >= 3:
            pcx = sum(p[0] for p in planted) / len(planted)
            pcy = sum(p[1] for p in planted) / len(planted)
            planted.sort(key=lambda p: math.atan2(p[1] - pcy, p[0] - pcx))
            self.support_poly = [(p[0], p[1], self.ground_z + 2.0) for p in planted]

            # Signed distance to each CCW polygon edge (positive = inside, negative = outside)
            min_margin = 1e9
            n = len(planted)
            for k in range(n):
                ax, ay = planted[k][0], planted[k][1]
                bx, by = planted[(k + 1) % n][0], planted[(k + 1) % n][1]
                ex, ey = bx - ax, by - ay
                elen = math.hypot(ex, ey)
                if elen < 1e-4:
                    continue
                # Inward normal for CCW polygon is (-ey/elen, +ex/elen)
                d_edge = ((gx - ax) * (-ey) + (gy - ay) * ex) / elen
                if d_edge < min_margin:
                    min_margin = d_edge
            self.cog_margin_mm = min_margin
            self.cog_stable = (min_margin >= 0.0)
            overhang_wx = (gx - pcx) if min_margin < 0.0 else 0.0
            overhang_wy = (gy - pcy) if min_margin < 0.0 else 0.0
        elif len(planted) == 2:
            self.support_poly = [(p[0], p[1], self.ground_z + 2.0) for p in planted]
            ax, ay = planted[0][0], planted[0][1]
            bx, by = planted[1][0], planted[1][1]
            ex, ey = bx - ax, by - ay
            elen2 = max(1e-4, ex * ex + ey * ey)
            t = _clamp(((gx - ax) * ex + (gy - ay) * ey) / elen2, 0.0, 1.0)
            cx, cy = ax + ex * t, ay + ey * t
            dist = math.hypot(gx - cx, gy - cy)
            # Dynamic trot tolerates brief 2-foot diagonal support; static 2-foot dance tips!
            if self.walking_active:
                self.cog_margin_mm = max(0.0, 18.0 - dist)
                self.cog_stable = (dist < 28.0)
                overhang_wx = overhang_wy = 0.0
            else:
                self.cog_margin_mm = -dist
                self.cog_stable = (dist < 8.0)
                overhang_wx = gx - cx
                overhang_wy = gy - cy
        else:
            self.support_poly = []
            self.cog_margin_mm = 0.0 if self.airborne else -40.0
            self.cog_stable = self.airborne or (not self.armed) or (self.mode == MODE_SLEEP)
            overhang_wx = overhang_wy = 0.0

        # Physical tipping tilt when COG falls outside support polygon while armed & not sleeping/airborne
        des_tip_p, des_tip_r = 0.0, 0.0
        if (
            self.armed
            and (not self.airborne)
            and self.mode not in (MODE_SLEEP, MODE_DISARMED)
            and (not self.cog_stable)
            and self.cog_margin_mm < -2.0
        ):
            cy = math.cos(self.yaw)
            sy = math.sin(self.yaw)
            # Project overhang into robot body frame (+fwd, +left)
            ov_fwd = overhang_wx * cy + overhang_wy * sy
            ov_left = -overhang_wx * sy + overhang_wy * cy
            severity = _clamp((-self.cog_margin_mm) / 45.0, 0.0, 1.0)
            # Higher COG mount tips more sharply!
            h_gain = 1.0 + max(0.0, self.cog_mount["cog"][2]) / 40.0
            ang_max = math.radians(19.0) * severity * h_gain
            ov_len = max(1.0, math.hypot(ov_fwd, ov_left))
            # Forward overhang dips nose DOWN (-pitch); Left overhang dips left side DOWN (-roll)
            des_tip_p = _clamp(-(ov_fwd / ov_len) * ang_max, -0.36, 0.36)
            des_tip_r = _clamp(-(ov_left / ov_len) * ang_max, -0.36, 0.36)

        t_alpha = min(1.0, 7.5 * dt)
        self.tip_pitch += (des_tip_p - self.tip_pitch) * t_alpha
        self.tip_roll += (des_tip_r - self.tip_roll) * t_alpha

    def _body_to_world_basis(self):
        """Returns 3 orthonormal world axes (fwd, left, up) for the robot torso."""
        # Combine user attitude pitch/roll with terrain ramp slope and physical COG tip tilt
        pitch = self.vis_pitch + self.terrain_pitch + self.tip_pitch
        roll = self.vis_roll + self.terrain_roll + self.tip_roll

        # R_local = Ry(-pitch) * Rx(+roll)
        cp = math.cos(-pitch)
        sp = math.sin(-pitch)
        cr = math.cos(roll)
        sr = math.sin(roll)

        # Columns of R_local:
        # ex = (cp, 0, -sp)
        # ey = (sp*sr, cr, cp*sr)
        # ez = (sp*cr, -sr, cp*cr)
        cy = math.cos(self.yaw)
        sy = math.sin(self.yaw)

        def rot_yaw(v):
            return (v[0] * cy - v[1] * sy, v[0] * sy + v[1] * cy, v[2])

        bx = rot_yaw((cp, 0.0, -sp))
        by = rot_yaw((sp * sr, cr, cp * sr))
        bz = rot_yaw((sp * cr, -sr, cp * cr))
        return bx, by, bz

    def body_point_to_world(self, px, py, pz):
        bx, by, bz, origin = self.body_matrix
        return (
            origin[0] + bx[0] * px + by[0] * py + bz[0] * pz,
            origin[1] + bx[1] * px + by[1] * py + bz[1] * pz,
            origin[2] + bx[2] * px + by[2] * py + bz[2] * pz,
        )

    def _update_world_skeleton(self):
        bx, by, bz = self._body_to_world_basis()
        origin = (self.world_x, self.world_y, self.world_z)
        self.body_matrix = (bx, by, bz, origin)

        half_l = self.cfg["bodyL"] * 0.5
        half_w = self.cfg["bodyW"] * 0.5
        coxa = self.cfg["coxa"]

        for i in range(4):
            is_front = i in (0, 1)
            is_left = i in (0, 2)
            front_sign = 1.0 if is_front else -1.0
            left_sign = 1.0 if is_left else -1.0

            hip_x = front_sign * half_l
            hip_y = left_sign * half_w
            hip_z = 0.0

            coxa_deg, femur_deg, tibia_deg = self.current_angles[i]
            coxa_rad = math.radians(coxa_deg - 90.0)
            cc = math.cos(coxa_rad)
            sc = math.sin(coxa_rad)

            # 2D 4-bar FK in leg plane (u = -x_rel, v = up along rotated leg plane)
            s1_2d, s2_2d, horn_2d, knee_2d, cow_2d, foot_2d = solve_4bar_fk_2d(
                self.cfg, femur_deg, tibia_deg
            )

            # Map leg-plane (u, v) into body frame:
            # At coxa_rad = 0: outward = +left_sign*Y_b, down = -Z_b
            # When coxa rotates by coxa_rad (matching atan2(y, -z) - atan2(coxa, L_p)):
            #   outward_y = coxa*cos(coxa_rad) - v*sin(coxa_rad)
            #   z_rel     = coxa*sin(coxa_rad) + v*cos(coxa_rad)
            # Let's verify: at v = -L_p:
            #   y = coxa*cc + L_p*sc
            #   z = coxa*sc - L_p*cc
            #   => atan2(y, -z) = coxa_rad + atan2(coxa, L_p) -> EXACT inverse of calculate_ik!
            def leg2d_to_world(u, v):
                px = hip_x - u
                y_out = coxa * cc - v * sc
                z_rel = coxa * sc + v * cc
                py = hip_y + left_sign * y_out
                pz = hip_z + z_rel
                return (
                    origin[0] + bx[0] * px + by[0] * py + bz[0] * pz,
                    origin[1] + bx[1] * px + by[1] * py + bz[1] * pz,
                    origin[2] + bx[2] * px + by[2] * py + bz[2] * pz,
                )

            self.world_legs[i] = {
                "hip": self.body_point_to_world(hip_x, hip_y, hip_z),
                "shoulder": leg2d_to_world(s1_2d[0], s1_2d[1]),
                "s2": leg2d_to_world(s2_2d[0], s2_2d[1]),
                "horn_tip": leg2d_to_world(horn_2d[0], horn_2d[1]),
                "knee": leg2d_to_world(knee_2d[0], knee_2d[1]),
                "cowbell": leg2d_to_world(cow_2d[0], cow_2d[1]),
                "foot": leg2d_to_world(foot_2d[0], foot_2d[1]),
                "in_swing": self.leg_in_swing[i],
            }

    @property
    def display_mode_name(self):
        if not self.armed or self.mode == MODE_DISARMED:
            return "DISARMED"
        if self.airborne:
            return "JUMP!"
        if self.running_active:
            return "RUN!"
        return MODE_NAMES.get(self.mode, "STAND")

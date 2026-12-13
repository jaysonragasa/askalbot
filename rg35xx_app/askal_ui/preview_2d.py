"""Reusable live 2D animated quadruped & gait-timing preview widgets for RG35XX H tabs."""

import math

from .constants import eval_swing_curve

TROT_OFFSETS = (0.00, 0.50, 0.50, 0.00)  # FL, FR, RL, RR
WALK_OFFSETS = (0.00, 0.50, 0.75, 0.25)


def solve_4bar_2d(p, foot_x_plane, foot_y_plane):
    """Solve 2D 4-bar leg IK in the leg plane (u = -x_body, v = -L_p).

    Returns (kx, ky, fx, fy, cx, cy, hx, hy, ik_ok).
    """
    femur = p.get("femur", 80.0)
    tibia = p.get("tibia", 88.0)
    cowbell = p.get("cowbell", 45.1)
    horn = p.get("horn", 26.0)
    rod = p.get("rod", 100.0)
    s2x = p.get("s2x", 20.0)
    s2y = p.get("s2y", 20.0)

    dist = math.hypot(foot_x_plane, foot_y_plane)
    if dist < 1.0:
        foot_y_plane = -80.0
        dist = 80.0

    min_leg = abs(femur - tibia) + 0.5
    max_leg = (femur + tibia) - 0.5
    leg_ok = (min_leg <= dist <= max_leg)
    c_dist = max(min_leg, min(max_leg, dist))
    scale = c_dist / dist
    fx = foot_x_plane * scale
    fy = foot_y_plane * scale

    alpha = math.atan2(fy, fx)
    cos_beta = (femur * femur + c_dist * c_dist - tibia * tibia) / max(1e-5, 2.0 * femur * c_dist)
    cos_beta = max(-1.0, min(1.0, cos_beta))
    theta_f = alpha + math.acos(cos_beta)

    kx = femur * math.cos(theta_f)
    ky = femur * math.sin(theta_f)
    theta_t = math.atan2(fy - ky, fx - kx)

    cx = kx - cowbell * math.cos(theta_t)
    cy = ky - cowbell * math.sin(theta_t)

    dx_r = cx - s2x
    dy_r = cy - s2y
    d_raw = math.hypot(dx_r, dy_r)
    min_d = abs(rod - horn) + 0.5
    max_d = (rod + horn) - 0.5
    rod_ok = (min_d <= d_raw <= max_d)
    d_clamped = max(min_d, min(max_d, d_raw))

    gamma = math.atan2(dy_r, dx_r)
    cos_phi = (horn * horn + d_clamped * d_clamped - rod * rod) / max(1e-5, 2.0 * horn * d_clamped)
    cos_phi = max(-1.0, min(1.0, cos_phi))
    theta_h = gamma + math.acos(cos_phi)

    hx = s2x + horn * math.cos(theta_h)
    hy = s2y + horn * math.sin(theta_h)

    return kx, ky, fx, fy, cx, cy, hx, hy, (leg_ok and rod_ok)


def estimate_swing_req_dps(p, ix, iy, iz, stride_l, step_h, swing_curve, air_s):
    """Estimate average required Femur/Tibia angular speed (deg/s) during the air swing."""
    coxa = p.get("coxa", 26.53)
    s2x = p.get("s2x", 20.0)
    s2y = p.get("s2y", 20.0)
    air_s = max(0.08, float(air_s))
    prev_f = None
    prev_t = None
    tot_f = 0.0
    tot_t = 0.0
    half_s = 0.5 * stride_l
    for k in range(9):
        s = k / 8.0
        s_h, z_a = eval_swing_curve(swing_curve, s)
        x = ix - half_s + stride_l * s_h
        z = iz + step_h * z_a
        l_yz = math.hypot(iy, z)
        l_p = math.sqrt(max(1.0, l_yz * l_yz - coxa * coxa))
        kx, ky, _, _, _, _, hx, hy, _ = solve_4bar_2d(p, -x, -l_p)
        f_deg = math.degrees(math.atan2(ky, kx))
        t_deg = math.degrees(math.atan2(hy - s2y, hx - s2x))
        if prev_f is not None:
            df = abs((f_deg - prev_f + 180.0) % 360.0 - 180.0)
            dt_ = abs((t_deg - prev_t + 180.0) % 360.0 - 180.0)
            tot_f += df
            tot_t += dt_
        prev_f, prev_t = f_deg, t_deg
    return max(tot_f, tot_t) / air_s


def _eval_leg_gait_offset(leg_phase, swing_duty, stride_l, step_h, swing_curve):
    """Evaluate (dx_body, dz_body, in_swing) matching GaitEngine::update."""
    half_s = 0.5 * stride_l
    if leg_phase < swing_duty:
        s = leg_phase / max(1e-4, swing_duty)
        s_h, z_a = eval_swing_curve(swing_curve, s)
        return -half_s + (2.0 * half_s) * s_h, step_h * z_a, True
    s = (leg_phase - swing_duty) / max(1e-4, 1.0 - swing_duty)
    return half_s - (2.0 * half_s) * s, 0.0, False


def draw_side_dog_animation(
    gfx,
    vx,
    vy,
    vw,
    vh,
    p,
    ix,
    iy,
    iz,
    step_h,
    stride_l,
    swing_curve,
    gait_phase,
    swing_duty,
    title="LIVE SIDE-VIEW GAIT PREVIEW",
    ground_scroll_mm=0.0,
    highlight_swing=True,
    show_arch=True,
    animate_trot=True,
    title_align="center_both",
    title_x=None,
    leg_starts=None,
    leg_colors=None,
):
    """Draw a live animated side-view 4-bar AskalBot dog inside (vx, vy, vw, vh).

    Facing right (+X body -> right on screen). Returns all_ik_ok.
    """
    gfx.fill_rect(vx, vy, vw, vh, 10, 14, 24)
    gfx.draw_rect(vx, vy, vw, vh, 45, 58, 88)
    tx_title = (vx + vw // 2) if title_x is None else title_x
    gfx.render_text(title, tx_title, vy + 11, gfx.font_small, 0, 229, 255, align=title_align)

    # Inner plot region
    px0, py0 = vx + 6, vy + 22
    pw, ph = vw - 12, vh - 42
    gfx.fill_rect(px0, py0, pw, ph, 13, 18, 30)
    gfx.draw_rect(px0, py0, pw, ph, 32, 42, 66)

    body_l = p.get("bodyL", 243.0)
    coxa = p.get("coxa", 26.53)
    half_l = body_l * 0.5

    # Auto-scale cleanly for both MG996R (bodyL=243) and MG90S (bodyL=147)
    total_w_mm = body_l + 150.0
    total_h_mm = 210.0
    scale = min((pw - 18) / total_w_mm, (ph - 22) / total_h_mm)
    scale = max(0.45, min(0.95, scale))

    floor_y = py0 + ph - 16
    center_x = px0 + pw * 0.5
    hip_z_mm = -iz  # positive height above floor

    def to_px(world_x_mm, world_z_mm):
        sx = int(round(center_x + world_x_mm * scale))
        sy = int(round(floor_y - world_z_mm * scale))
        sx = max(px0 + 2, min(px0 + pw - 2, sx))
        sy = max(py0 + 2, min(py0 + ph - 2, sy))
        return sx, sy

    # Subtle background horizontal grid every 40mm
    for g_mm in (40, 80, 120, 160):
        _, gy = to_px(0.0, g_mm)
        if py0 + 4 < gy < floor_y - 2:
            gfx.draw_line(px0 + 2, gy, px0 + pw - 2, gy, 22, 30, 48)

    # Floor line + scrolling ground conveyor ticks so gait push speed is immediately visible!
    gfx.draw_line(px0 + 2, floor_y, px0 + pw - 2, floor_y, 64, 88, 126)
    tick_spacing_mm = 40.0
    shift_mm = ground_scroll_mm % tick_spacing_mm
    x_mm = -total_w_mm * 0.55 - shift_mm
    while x_mm < total_w_mm * 0.55:
        tx, _ = to_px(x_mm, 0.0)
        if px0 + 4 < tx < px0 + pw - 4:
            gfx.draw_line(tx, floor_y, tx - 5, floor_y + 7, 46, 66, 98)
        x_mm += tick_spacing_mm

    # Draw glowing expected foot-arch path under front & rear hips (FL & RL)
    if show_arch:
        for hip_x_mm in (-half_l, +half_l):
            prev_pt = None
            steps = 20
            for k in range(steps + 1):
                s = k / float(steps)
                s_h, z_a = eval_swing_curve(swing_curve, s)
                ax = hip_x_mm + ix - 0.5 * stride_l + stride_l * s_h
                az = step_h * z_a
                pt = to_px(ax, az)
                if prev_pt is not None:
                    gfx.draw_line(prev_pt[0], prev_pt[1], pt[0], pt[1], 32, 130, 96)
                prev_pt = pt
            # Base stance segment along floor
            p_st0 = to_px(hip_x_mm + ix - 0.5 * stride_l, 0.0)
            p_st1 = to_px(hip_x_mm + ix + 0.5 * stride_l, 0.0)
            gfx.draw_line(p_st0[0], p_st0[1], p_st1[0], p_st1[1], 30, 92, 128)

    # Helper to draw one 4-bar leg at (hip_x_mm, hip_z_mm)
    # Note: in solve_4bar_2d, +u is -x_body (rearward), so world_x = hip_x_mm - u!
    all_ok = True

    def draw_leg(leg_idx, hip_x_mm, is_near):
        nonlocal all_ok
        if animate_trot:
            if leg_starts is not None:
                leg_phase = (gait_phase - leg_starts[leg_idx] + 1.0) % 1.0
            else:
                leg_phase = (gait_phase + TROT_OFFSETS[leg_idx]) % 1.0
            gx, gz, in_swing = _eval_leg_gait_offset(leg_phase, swing_duty, stride_l, step_h, swing_curve)
        else:
            gx, gz, in_swing = 0.0, 0.0, False

        tx = ix + gx
        tz = iz + gz
        l_yz = math.hypot(iy, tz)
        l_p = math.sqrt(max(1.0, l_yz * l_yz - coxa * coxa))

        kx, ky, fx, fy, cx_p, cy_p, hx, hy, ok = solve_4bar_2d(p, -tx, -l_p)
        if not ok:
            all_ok = False

        # Slight vertical parallax for far-side legs so all 4 legs are distinguishable!
        z_off = 0.0 if is_near else 4.0
        p_s1 = to_px(hip_x_mm, hip_z_mm + z_off)
        p_s2 = to_px(hip_x_mm - p.get("s2x", 20.0), hip_z_mm + p.get("s2y", 20.0) + z_off)
        p_k = to_px(hip_x_mm - kx, hip_z_mm + ky + z_off)
        p_f = to_px(hip_x_mm - fx, hip_z_mm + fy + z_off)
        p_c = to_px(hip_x_mm - cx_p, hip_z_mm + cy_p + z_off)
        p_h = to_px(hip_x_mm - hx, hip_z_mm + hy + z_off)

        custom_col = leg_colors.get(leg_idx) if leg_colors else None

        if not is_near:
            if custom_col is not None:
                f_col = custom_col if in_swing else (custom_col[0] // 2, custom_col[1] // 2, custom_col[2] // 2)
            else:
                f_col = (54, 72, 104) if not (highlight_swing and in_swing) else (112, 68, 98)
            gfx.draw_thick_line(p_s1[0], p_s1[1], p_k[0], p_k[1], 3, f_col[0], f_col[1], f_col[2])
            gfx.draw_thick_line(p_k[0], p_k[1], p_f[0], p_f[1], 3, f_col[0], f_col[1], f_col[2])
            gfx.fill_circle(p_f[0], p_f[1], 3, min(255, f_col[0] + 30), min(255, f_col[1] + 30), min(255, f_col[2] + 30))
            return

        # Near-side foreground leg with FULL 4-Bar Linkage detail!
        if custom_col is not None:
            fem_col = custom_col if in_swing else (custom_col[0] // 2 + 25, custom_col[1] // 2 + 25, custom_col[2] // 2 + 25)
            tib_col = (245, 248, 255) if in_swing else (185, 200, 222)
            foot_col = custom_col if in_swing else (0, 230, 118)
        elif highlight_swing and in_swing:
            fem_col = (244, 114, 182)   # Bright pink/magenta during fast swing
            tib_col = (255, 196, 64)    # Warm amber tibia in air
            foot_col = (255, 214, 0)    # Gold airborne foot
        else:
            fem_col = (56, 189, 248)    # Cyan femur during stance
            tib_col = (210, 226, 245)   # Crisp silver-white tibia
            foot_col = (0, 230, 118)    # Emerald planted foot

        # 4-bar linkage struts (horn, pushrod, cowbell)
        gfx.draw_thick_line(p_k[0], p_k[1], p_c[0], p_c[1], 2, 196, 112, 255)
        gfx.draw_thick_line(p_s2[0], p_s2[1], p_h[0], p_h[1], 2, 250, 204, 21)
        gfx.draw_thick_line(p_h[0], p_h[1], p_c[0], p_c[1], 2, 251, 146, 60)

        # Primary femur & tibia
        gfx.draw_thick_line(p_s1[0], p_s1[1], p_k[0], p_k[1], 4, fem_col[0], fem_col[1], fem_col[2])
        gfx.draw_thick_line(p_k[0], p_k[1], p_f[0], p_f[1], 4, tib_col[0], tib_col[1], tib_col[2])

        # Joint caps
        gfx.fill_circle(p_s1[0], p_s1[1], 4, 56, 189, 248)
        gfx.fill_circle(p_s2[0], p_s2[1], 3, 250, 204, 21)
        gfx.fill_circle(p_k[0], p_k[1], 3, 235, 242, 255)
        gfx.fill_circle(p_f[0], p_f[1], 4, foot_col[0], foot_col[1], foot_col[2])

    # 1. Far-side legs (FR=1, RR=3) behind torso
    draw_leg(1, +half_l, is_near=False)
    draw_leg(3, -half_l, is_near=False)

    # 2. Side-profile Torso Chassis (facing right: +half_l is Head!)
    p_tail = to_px(-half_l - 14.0, hip_z_mm + 16.0)
    p_head = to_px(+half_l + 18.0, hip_z_mm - 12.0)
    bx = min(p_tail[0], p_head[0])
    by = min(p_tail[1], p_head[1])
    bw = max(24, abs(p_head[0] - p_tail[0]))
    bh = max(14, abs(p_head[1] - p_tail[1]))
    gfx.fill_rect(bx, by, bw, bh, 46, 60, 90)
    gfx.draw_rect(bx, by, bw, bh, 96, 122, 168)
    # Top cyan spine cowl
    gfx.fill_rect(bx + 6, by - 3, max(12, bw - 14), 4, 0, 210, 245)
    # Front glowing visor eye (Head is on the right!)
    gfx.fill_circle(bx + bw - 3, by + bh // 2 - 1, 3, 0, 229, 255)

    # 3. Near-side legs (FL=0, RL=2) in front of torso
    draw_leg(0, +half_l, is_near=True)
    draw_leg(2, -half_l, is_near=True)

    return all_ok


def draw_front_stance_preview(gfx, vx, vy, vw, vh, p, iy, iz):
    """Draw a live front-view Coxa lateral spread (Init Y) & Height (Init Z) schematic."""
    gfx.fill_rect(vx, vy, vw, vh, 10, 14, 24)
    gfx.draw_rect(vx, vy, vw, vh, 45, 58, 88)
    gfx.render_text("FRONT VIEW: SPREAD (Y) & HEIGHT (Z)", vx + vw // 2, vy + 10, gfx.font_small, 0, 229, 255, align="center_both")

    px0, py0 = vx + 6, vy + 20
    pw, ph = vw - 12, vh - 38
    gfx.fill_rect(px0, py0, pw, ph, 13, 18, 30)
    gfx.draw_rect(px0, py0, pw, ph, 32, 42, 66)

    body_w = p.get("bodyW", 133.2)
    coxa = p.get("coxa", 26.53)
    half_w = body_w * 0.5
    hip_z = -iz

    scale = min((pw - 30) / max(180.0, body_w + 130.0), (ph - 16) / 160.0)
    scale = max(0.35, min(0.75, scale))
    cx = px0 + pw * 0.5
    floor_y = py0 + ph - 10

    def to_px(x_mm, z_mm):
        sx = int(round(cx + x_mm * scale))
        sy = int(round(floor_y - z_mm * scale))
        return max(px0 + 2, min(px0 + pw - 2, sx)), max(py0 + 2, min(py0 + ph - 2, sy))

    # Floor & center symmetry axis
    gfx.draw_line(px0 + 4, floor_y, px0 + pw - 4, floor_y, 64, 88, 126)
    gfx.draw_line(int(cx), py0 + 3, int(cx), floor_y, 26, 36, 56)

    # Front torso box
    tl = to_px(-half_w, hip_z + 16.0)
    br = to_px(+half_w, hip_z - 12.0)
    gfx.fill_rect(tl[0], tl[1], max(16, br[0] - tl[0]), max(10, br[1] - tl[1]), 46, 60, 90)
    gfx.draw_rect(tl[0], tl[1], max(16, br[0] - tl[0]), max(10, br[1] - tl[1]), 96, 122, 168)
    # Twin visor eyes
    ey = (tl[1] + br[1]) // 2
    gfx.fill_circle(int(cx - 10), ey, 2, 0, 229, 255)
    gfx.fill_circle(int(cx + 10), ey, 2, 0, 229, 255)

    # Solve exact 3DOF Coxa Roll angle in Y-Z plane for both Left (-X screen) & Right (+X screen)
    l_yz = math.hypot(iy, iz)
    l_p = math.sqrt(max(1.0, l_yz * l_yz - coxa * coxa))
    coxa_rad = math.atan2(iy, -iz) - math.atan2(coxa, l_p)
    cc = math.cos(coxa_rad)
    sc = math.sin(coxa_rad)

    for side in (-1.0, 1.0):
        hip_pt = to_px(side * half_w, hip_z)
        sh_x = side * (half_w + coxa * cc)
        sh_z = hip_z + coxa * sc
        sh_pt = to_px(sh_x, sh_z)
        ft_pt = to_px(side * (half_w + iy), 0.0)

        gfx.draw_thick_line(hip_pt[0], hip_pt[1], sh_pt[0], sh_pt[1], 3, 148, 163, 184)
        gfx.draw_thick_line(sh_pt[0], sh_pt[1], ft_pt[0], ft_pt[1], 3, 56, 189, 248)
        gfx.fill_circle(hip_pt[0], hip_pt[1], 3, 148, 163, 184)
        gfx.fill_circle(sh_pt[0], sh_pt[1], 3, 0, 229, 255)
        gfx.fill_circle(ft_pt[0], ft_pt[1], 4, 0, 230, 118)

    gfx.render_text(
        f"Y:{iy:.1f}mm  |  Z:{iz:.1f}mm  |  Coxa:{math.degrees(coxa_rad):+.1f}°",
        vx + vw // 2, vy + vh - 9, gfx.font_small, 175, 200, 232, align="center_both",
    )


def draw_gait_timeline(gfx, vx, vy, vw, vh, gait_phase, swing_duty, air_ms, cycle_hz, stance_spd, swing_spd):
    """Draw a live 2-beat trot duty-cycle timing bar (Air vs Stance vs 4-Foot Overlap)."""
    gfx.fill_rect(vx, vy, vw, vh, 10, 14, 24)
    gfx.draw_rect(vx, vy, vw, vh, 45, 58, 88)
    gfx.render_text("2-BEAT TROT PHASE TIMELINE", vx + vw // 2, vy + 10, gfx.font_small, 236, 72, 153, align="center_both")

    bx = vx + 52
    bw = vw - 62
    bar_h = 18
    rows = [
        ("FL+RR", 0.00, vy + 24),
        ("FR+RL", 0.50, vy + 48),
    ]

    # Shade 4-foot overlap intervals (where BOTH pairs are in stance!)
    # Pair A air: [0, d), Pair B air: [0.5, 0.5 + d)
    d = max(0.05, min(0.50, swing_duty))
    if d < 0.495:
        ov1_x = bx + int(d * bw)
        ov1_w = max(1, int((0.50 - d) * bw))
        ov2_x = bx + int((0.50 + d) * bw)
        ov2_w = max(1, int((0.50 - d) * bw))
        for ox, ow in ((ov1_x, ov1_w), (ov2_x, ov2_w)):
            gfx.fill_rect(ox, vy + 22, ow, 46, 14, 52, 38)

    for label, offset, ry in rows:
        gfx.render_text(label, vx + 8, ry + bar_h // 2, gfx.font_small, 185, 202, 228, align="left_mid")
        # Full stance bar (Cyan)
        gfx.fill_rect(bx, ry, bw, bar_h, 24, 96, 134)
        gfx.draw_rect(bx, ry, bw, bar_h, 48, 72, 108)

        # Swing / Air segment (Pink-Magenta)
        sx = bx + int(offset * bw)
        sw = max(4, int(d * bw))
        gfx.fill_rect(sx, ry + 1, sw, bar_h - 2, 224, 62, 142)

        # Highlight overlap segment slightly greener inside the bar
        if d < 0.495:
            for ov_start in (d, 0.50 + d):
                ox = bx + int(ov_start * bw)
                ow = max(1, int((0.50 - d) * bw))
                gfx.fill_rect(ox, ry + 1, ow, bar_h - 2, 16, 148, 86)

    # Live sweeping gold playhead
    ph_x = bx + int((gait_phase % 1.0) * bw)
    gfx.draw_thick_line(ph_x, vy + 20, ph_x, vy + 68, 2, 255, 214, 0)

    overlap_pct = max(0, int(round((0.50 - d) * 200.0)))
    gfx.render_text(
        f"Air:{air_ms:.0f}ms ({int(round(d * 100))}%)  |  4-Foot Overlap: {overlap_pct}%",
        vx + vw // 2, vy + vh - 24, gfx.font_small, 236, 72, 153, align="center_both",
    )
    gfx.render_text(
        f"Cycle:{cycle_hz:.2f}Hz  |  Push:{stance_spd:.0f}  Arch:{swing_spd:.0f} d/s",
        vx + vw // 2, vy + vh - 10, gfx.font_small, 0, 229, 255, align="center_both",
    )


def draw_creep_phase_diagram(
    gfx, vx, vy, vw, vh, gait_phase, swing_duty, leg_starts, air_ms, cycle_hz, on_drag_leg=None
):
    """Draw interactive 4-channel CREEP gait phase timeline (FR, RL, FL, RR) with drag-to-slide bars."""
    gfx.fill_rect(vx, vy, vw, vh, 10, 14, 24)
    gfx.draw_rect(vx, vy, vw, vh, 45, 58, 88)
    gfx.render_text("4-LEG GAIT PHASE DIAGRAM (Drag Bars!)", vx + vw // 2, vy + 10, gfx.font_small, 0, 229, 255, align="center_both")

    bx = vx + 36
    bw = vw - 46
    bar_h = 16
    d = max(0.06, min(0.45, swing_duty))

    # Row order matches Petoi Bittle wave: FR (1), RL (2), FL (0), RR (3)
    rows = [
        ("FR", 1, (6, 182, 212)),
        ("RL", 2, (56, 189, 248)),
        ("FL", 0, (255, 196, 0)),
        ("RR", 3, (236, 72, 153)),
    ]

    air_count = 0
    for idx, (lbl, leg_idx, col) in enumerate(rows):
        ry = vy + 22 + idx * 21
        st = leg_starts[leg_idx] % 1.0
        lp = (gait_phase - st + 1.0) % 1.0
        in_air = (lp < d)
        if in_air:
            air_count += 1

        gfx.render_text(lbl, vx + 8, ry + bar_h // 2, gfx.font_small, col[0], col[1], col[2], align="left_mid")
        # Track background
        gfx.fill_rect(bx, ry, bw, bar_h, 18, 26, 42)
        gfx.draw_rect(bx, ry, bw, bar_h, 42, 58, 88)

        # Swing bar (handles wraparound across 1.0 -> 0.0 cleanly!)
        s0 = st
        s1 = st + d
        b_col = col if in_air else (int(col[0] * 0.72), int(col[1] * 0.72), int(col[2] * 0.72))
        if s1 <= 1.0:
            sx = bx + int(s0 * bw)
            sw = max(4, int(d * bw))
            gfx.fill_rect(sx, ry + 2, sw, bar_h - 4, b_col[0], b_col[1], b_col[2])
        else:
            sx1 = bx + int(s0 * bw)
            sw1 = max(2, bx + bw - sx1)
            sw2 = max(2, int((s1 - 1.0) * bw))
            gfx.fill_rect(sx1, ry + 2, sw1, bar_h - 4, b_col[0], b_col[1], b_col[2])
            gfx.fill_rect(bx, ry + 2, sw2, bar_h - 4, b_col[0], b_col[1], b_col[2])

        # Bright white start-edge handle tick
        hx = bx + int(s0 * bw)
        gfx.fill_rect(hx, ry + 1, 2, bar_h - 2, 255, 255, 255)

        if on_drag_leg is not None:
            def _make_drag(l_id):
                def _drag(mx, my):
                    p_new = max(0.0, min(0.99, (mx - bx) / float(max(1, bw))))
                    on_drag_leg(l_id, p_new)
                return _drag

            cb = _make_drag(leg_idx)
            gfx.register_hotspot(
                bx - 4, ry, bw + 8, bar_h,
                on_click=lambda fn=cb: fn(gfx.mouse_x, gfx.mouse_y),
                on_drag=cb,
            )

    # Sweeping gold playhead across all 4 leg tracks
    ph_x = bx + int((gait_phase % 1.0) * bw)
    gfx.draw_thick_line(ph_x, vy + 20, ph_x, vy + 104, 2, 255, 214, 0)

    delay_frac = (leg_starts[2] - leg_starts[1] + 1.0) % 1.0
    delay_ms = int(round((delay_frac / max(0.1, cycle_hz)) * 1000.0))
    planted = 4 - air_count
    gfx.render_text(
        f"Air:{air_ms:.0f}ms | FR->RL:{delay_ms}ms | {planted} Feet Down",
        vx + vw // 2, vy + vh - 12, gfx.font_small, 180, 206, 236, align="center_both",
    )

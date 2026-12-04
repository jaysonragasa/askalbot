"""GPU-accelerated SDL_RenderGeometry 3D renderer, camera rig, and AskalBot mesh drawer."""

import math
import struct
import ctypes
from operator import itemgetter

from askal_ui.constants import SCREEN_W, SCREEN_H
from askal_ui.sdl_gfx import sdl, SDL_Rect
from .sim_robot import MODE_DISARMED, MODE_SLEEP, MODE_WALK, MODE_TROT, MODE_RUN, MODE_DANCE

# Bind SDL_RenderGeometry & SDL_RenderSetClipRect once
sdl.SDL_RenderGeometry.argtypes = [
    ctypes.c_void_p,  # renderer
    ctypes.c_void_p,  # texture (None for untextured vertex-colored triangles)
    ctypes.c_void_p,  # const SDL_Vertex *vertices
    ctypes.c_int,     # num_vertices
    ctypes.c_void_p,  # const int *indices (None for non-indexed triangle list)
    ctypes.c_int,     # num_indices
]
sdl.SDL_RenderGeometry.restype = ctypes.c_int
sdl.SDL_RenderSetClipRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderSetClipRect.restype = ctypes.c_int

CAM_CHASE = 0
CAM_ORBIT = 1
CAM_SIDE_4BAR = 2
CAM_TOP_DOWN = 3

CAM_NAMES = {
    CAM_CHASE: "CHASE",
    CAM_ORBIT: "ORBIT",
    CAM_SIDE_4BAR: "4-BAR",
    CAM_TOP_DOWN: "TOP",
}

# Precompiled binary vertex layout matching C SDL_Vertex (20 bytes, 4-byte aligned):
#   SDL_FPoint position (float x, float y)
#   SDL_Color  color    (uint8 r, g, b, a)
#   SDL_FPoint texcoord (float u, float v)
_VERT_STRUCT = struct.Struct("<ffBBBBff")
_MAX_TRIS = 2600
_MAX_VERTS = _MAX_TRIS * 3

# Fixed sun light direction (normalized) for clean 3D flat shading
_SUN_X, _SUN_Y, _SUN_Z = 0.44, 0.34, 0.83


def _norm3(x, y, z):
    l = math.sqrt(x * x + y * y + z * z)
    if l < 1e-6:
        return 0.0, 0.0, 1.0
    inv = 1.0 / l
    return x * inv, y * inv, z * inv


def _cross3(ax, ay, az, bx, by, bz):
    return (
        ay * bz - az * by,
        az * bx - ax * bz,
        ax * by - ay * bx,
    )


def _shade_color(col, nx, ny, nz, ambient=0.44):
    ndotl = max(0.0, nx * _SUN_X + ny * _SUN_Y + nz * _SUN_Z)
    f = ambient + (1.0 - ambient) * ndotl
    return (
        min(255, int(col[0] * f)),
        min(255, int(col[1] * f)),
        min(255, int(col[2] * f)),
    )


class Camera3D:
    """Spring-damped multi-mode 3D camera following AskalBot."""

    def __init__(self):
        self.mode = CAM_CHASE
        self.orbit_yaw = -0.75
        self.orbit_pitch = 0.40
        self.zoom = 1.0

        self.pos = [-680.0, -240.0, 380.0]
        self.target = [0.0, 0.0, 95.0]
        self.fov_scale = 520.0

        # Cached camera orthonormal basis (right, up, fwd)
        self.right = (0.0, -1.0, 0.0)
        self.up = (0.0, 0.0, 1.0)
        self.fwd = (1.0, 0.0, 0.0)

    def cycle_mode(self):
        self.mode = (self.mode + 1) % 4

    def adjust_orbit(self, dyaw, dpitch=0.0):
        self.orbit_yaw += dyaw
        self.orbit_pitch = max(0.14, min(1.25, self.orbit_pitch + dpitch))

    def snap_to(self, robot):
        self.update(1.0, robot)

    def update(self, dt, robot):
        rx, ry, rz = robot.world_x, robot.world_y, robot.world_z
        cy = math.cos(robot.yaw)
        sy = math.sin(robot.yaw)
        scale = 1.0 if robot.cfg["name"] == "MG996R" else 0.78

        if self.mode == CAM_CHASE:
            dist = 820.0 * scale * self.zoom
            height = 355.0 * scale * self.zoom
            # Slight dynamic pull-back when sprinting!
            if robot.running_active:
                dist *= 1.12
            des_pos = (
                rx - cy * dist,
                ry - sy * dist,
                rz + height,
            )
            des_tgt = (
                rx + cy * 210.0 * scale,
                ry + sy * 210.0 * scale,
                rz + 12.0,
            )
            self.fov_scale = 520.0
        elif self.mode == CAM_ORBIT:
            dist = 660.0 * scale * self.zoom
            ang = robot.yaw + math.pi + self.orbit_yaw
            cp = math.cos(self.orbit_pitch)
            sp = math.sin(self.orbit_pitch)
            des_pos = (
                rx + math.cos(ang) * dist * cp,
                ry + math.sin(ang) * dist * cp,
                rz + dist * sp,
            )
            des_tgt = (rx, ry, rz - 10.0)
            self.fov_scale = 540.0
        elif self.mode == CAM_SIDE_4BAR:
            # Close-up right-side profile camera showcasing the entire 4-bar linkage & foot arch!
            dist = 565.0 * scale * self.zoom
            # Right side of robot is (+sin(yaw), -cos(yaw))
            des_pos = (
                rx + sy * dist - cy * 18.0,
                ry - cy * dist - sy * 18.0,
                rz + 48.0 * scale,
            )
            des_tgt = (rx, ry, rz - 28.0 * scale)
            self.fov_scale = 560.0
        else:  # CAM_TOP_DOWN
            dist = 980.0 * scale * self.zoom
            des_pos = (
                rx - cy * 150.0,
                ry - sy * 150.0,
                rz + dist,
            )
            des_tgt = (rx + cy * 60.0, ry + sy * 60.0, rz - 20.0)
            self.fov_scale = 520.0

        alpha = min(1.0, dt * 8.5)
        for i in range(3):
            self.pos[i] += (des_pos[i] - self.pos[i]) * alpha
            self.target[i] += (des_tgt[i] - self.target[i]) * alpha
        # Never clip camera below floor
        self.pos[2] = max(35.0, self.pos[2])

        # Build look-at basis
        fx, fy, fz = _norm3(
            self.target[0] - self.pos[0],
            self.target[1] - self.pos[1],
            self.target[2] - self.pos[2],
        )
        # Right = normalize(fwd x world_up(0,0,1))
        rx_v, ry_v, rz_v = _norm3(fy, -fx, 0.0)
        ux_v, uy_v, uz_v = _cross3(rx_v, ry_v, rz_v, fx, fy, fz)

        self.fwd = (fx, fy, fz)
        self.right = (rx_v, ry_v, rz_v)
        self.up = (ux_v, uy_v, uz_v)


class Renderer3D:
    """Fast painter's-algorithm 3D engine backed by a single batched SDL_RenderGeometry call."""

    NEAR_CLIP = 45.0
    CX = SCREEN_W * 0.5
    CY = SCREEN_H * 0.5

    def __init__(self, gfx):
        self.gfx = gfx
        self.rend = gfx.rend
        self.cam = Camera3D()
        # Active viewport bounds (defaults to full 640x480 screen; overridable for embedded UI panels!)
        self.vp_x = 0.0
        self.vp_y = 0.0
        self.vp_w = float(SCREEN_W)
        self.vp_h = float(SCREEN_H)
        self.CX = SCREEN_W * 0.5
        self.CY = SCREEN_H * 0.5
        self._fov_mult = 1.0
        # Reusable native vertex buffer for single-call GPU rendering
        self._vbuf = bytearray(_MAX_VERTS * 20)
        self._vptr = (ctypes.c_char * len(self._vbuf)).from_buffer(self._vbuf)
        # Per-frame depth-sorted triangle queue:
        # (depth, x0, y0, x1, y1, x2, y2, r, g, b, a)
        self._tris = []

    def set_viewport(self, x, y, w, h):
        self.vp_x = float(x)
        self.vp_y = float(y)
        self.vp_w = float(w)
        self.vp_h = float(h)
        self.CX = self.vp_x + self.vp_w * 0.5
        self.CY = self.vp_y + self.vp_h * 0.5
        self._fov_mult = min(self.vp_w / float(SCREEN_W), self.vp_h / float(SCREEN_H))

    @property
    def _eff_fov(self):
        return self.cam.fov_scale * self._fov_mult

    def project(self, wx, wy, wz):
        """Transform world point to (sx, sy, cam_z) or None if behind near plane."""
        dx = wx - self.cam.pos[0]
        dy = wy - self.cam.pos[1]
        dz = wz - self.cam.pos[2]

        fx, fy, fz = self.cam.fwd
        cz = dx * fx + dy * fy + dz * fz
        if cz < self.NEAR_CLIP:
            return None

        rx, ry, rz = self.cam.right
        ux, uy, uz = self.cam.up
        cx = dx * rx + dy * ry + dz * rz
        cy = dx * ux + dy * uy + dz * uz

        inv = self._eff_fov / cz
        sx = self.CX + cx * inv
        sy = self.CY - cy * inv
        return sx, sy, cz

    def _project_clipped_line(self, p0, p1):
        """Clip a 3D line segment against the camera near plane and project both endpoints."""
        px, py, pz = self.cam.pos
        fx, fy, fz = self.cam.fwd
        rx, ry, rz = self.cam.right
        ux, uy, uz = self.cam.up

        d0x, d0y, d0z = p0[0] - px, p0[1] - py, p0[2] - pz
        d1x, d1y, d1z = p1[0] - px, p1[1] - py, p1[2] - pz

        z0 = d0x * fx + d0y * fy + d0z * fz
        z1 = d1x * fx + d1y * fy + d1z * fz
        near = self.NEAR_CLIP
        if z0 < near and z1 < near:
            return None

        x0 = d0x * rx + d0y * ry + d0z * rz
        y0 = d0x * ux + d0y * uy + d0z * uz
        x1 = d1x * rx + d1y * ry + d1z * rz
        y1 = d1x * ux + d1y * uy + d1z * uz

        if z0 < near:
            t = (near - z0) / max(1e-5, z1 - z0)
            x0 += (x1 - x0) * t
            y0 += (y1 - y0) * t
            z0 = near
        elif z1 < near:
            t = (near - z1) / max(1e-5, z0 - z1)
            x1 += (x0 - x1) * t
            y1 += (y0 - y1) * t
            z1 = near

        f = self._eff_fov
        sx0 = self.CX + (x0 * f) / z0
        sy0 = self.CY - (y0 * f) / z0
        sx1 = self.CX + (x1 * f) / z1
        sy1 = self.CY - (y1 * f) / z1
        return sx0, sy0, z0, sx1, sy1, z1

    def _flush_grad_quad(self, x0, y0, x1, y1, top_col, bot_col):
        """Immediately draw a 2-triangle vertical gradient quad via SDL_RenderGeometry."""
        pack = _VERT_STRUCT.pack_into
        buf = self._vbuf
        tr, tg, tb, ta = top_col
        br, bg, bb, ba = bot_col
        # Tri 1: TL, TR, BR
        pack(buf, 0, x0, y0, tr, tg, tb, ta, 0.0, 0.0)
        pack(buf, 20, x1, y0, tr, tg, tb, ta, 0.0, 0.0)
        pack(buf, 40, x1, y1, br, bg, bb, ba, 0.0, 0.0)
        # Tri 2: TL, BR, BL
        pack(buf, 60, x0, y0, tr, tg, tb, ta, 0.0, 0.0)
        pack(buf, 80, x1, y1, br, bg, bb, ba, 0.0, 0.0)
        pack(buf, 100, x0, y1, br, bg, bb, ba, 0.0, 0.0)
        sdl.SDL_RenderGeometry(self.rend, None, self._vptr, 6, None, 0)

    def _queue_tri_screen(self, depth, x0, y0, x1, y1, x2, y2, r, g, b, a=255):
        # Quick 2D frustum reject
        if (x0 < -40 and x1 < -40 and x2 < -40) or (x0 > SCREEN_W + 40 and x1 > SCREEN_W + 40 and x2 > SCREEN_W + 40):
            return
        if (y0 < -40 and y1 < -40 and y2 < -40) or (y0 > SCREEN_H + 40 and y1 > SCREEN_H + 40 and y2 > SCREEN_H + 40):
            return
        if len(self._tris) < _MAX_TRIS:
            self._tris.append((depth, x0, y0, x1, y1, x2, y2, r, g, b, a))

    def queue_tri_3d(self, p0, p1, p2, col, a=255, shade=True, depth_bias=0.0):
        s0 = self.project(*p0)
        if not s0:
            return
        s1 = self.project(*p1)
        if not s1:
            return
        s2 = self.project(*p2)
        if not s2:
            return

        if shade:
            e1x, e1y, e1z = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            e2x, e2y, e2z = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            nx, ny, nz = _norm3(*_cross3(e1x, e1y, e1z, e2x, e2y, e2z))
            if nz < 0.0:
                nx, ny, nz = -nx, -ny, -nz
            r, g, b = _shade_color(col, nx, ny, nz)
        else:
            r, g, b = col

        depth = (s0[2] + s1[2] + s2[2]) * 0.333333 + depth_bias
        self._queue_tri_screen(depth, s0[0], s0[1], s1[0], s1[1], s2[0], s2[1], r, g, b, a)

    def queue_quad_3d(self, p0, p1, p2, p3, col, a=255, shade=True, depth_bias=0.0):
        s0 = self.project(*p0)
        if not s0:
            return
        s1 = self.project(*p1)
        if not s1:
            return
        s2 = self.project(*p2)
        if not s2:
            return
        s3 = self.project(*p3)
        if not s3:
            return

        if shade:
            e1x, e1y, e1z = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            e2x, e2y, e2z = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            nx, ny, nz = _norm3(*_cross3(e1x, e1y, e1z, e2x, e2y, e2z))
            if nz < 0.0:
                nx, ny, nz = -nx, -ny, -nz
            r, g, b = _shade_color(col, nx, ny, nz)
        else:
            r, g, b = col

        depth = (s0[2] + s1[2] + s2[2] + s3[2]) * 0.25 + depth_bias
        self._queue_tri_screen(depth, s0[0], s0[1], s1[0], s1[1], s2[0], s2[1], r, g, b, a)
        self._queue_tri_screen(depth, s0[0], s0[1], s2[0], s2[1], s3[0], s3[1], r, g, b, a)

    def queue_box_aabb(self, x0, y0, z0, x1, y1, z1, col, top_col=None, a=255):
        """Render a shaded axis-aligned 3D box (only visible faces toward camera)."""
        cx, cy, cz = self.cam.pos
        tcol = top_col or col
        # Top face (+Z)
        if cz > z1:
            self.queue_quad_3d((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), tcol, a=a)
        # +X face
        if cx > x1:
            self.queue_quad_3d((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1), col, a=a)
        # -X face
        if cx < x0:
            self.queue_quad_3d((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), col, a=a)
        # +Y face
        if cy > y1:
            self.queue_quad_3d((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), col, a=a)
        # -Y face
        if cy < y0:
            self.queue_quad_3d((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), col, a=a)

    def queue_oriented_box(self, origin, bx, by, bz, hx, hy, hz, col, top_col=None, front_col=None):
        """Render a shaded oriented 3D box defined by center + orthonormal axes + half extents."""
        ox, oy, oz = origin

        def pt(sx, sy, sz):
            return (
                ox + bx[0] * sx + by[0] * sy + bz[0] * sz,
                oy + bx[1] * sx + by[1] * sy + bz[1] * sz,
                oz + bx[2] * sx + by[2] * sy + bz[2] * sz,
            )

        # 8 corners: (-/+ hx, -/+ hy, -/+ hz)
        c000 = pt(-hx, -hy, -hz)
        c100 = pt(+hx, -hy, -hz)
        c110 = pt(+hx, +hy, -hz)
        c010 = pt(-hx, +hy, -hz)
        c001 = pt(-hx, -hy, +hz)
        c101 = pt(+hx, -hy, +hz)
        c111 = pt(+hx, +hy, +hz)
        c011 = pt(-hx, +hy, +hz)

        # Camera vector from box center for clean back-face culling
        vx = self.cam.pos[0] - ox
        vy = self.cam.pos[1] - oy
        vz = self.cam.pos[2] - oz

        faces = [
            (bz, +hz, (c001, c101, c111, c011), top_col or col),       # Top (+Z)
            ((-bz[0], -bz[1], -bz[2]), +hz, (c010, c110, c100, c000), col),  # Bottom (-Z)
            (bx, +hx, (c100, c110, c111, c101), front_col or col),     # Front (+X)
            ((-bx[0], -bx[1], -bx[2]), +hx, (c010, c000, c001, c011), col),  # Back (-X)
            (by, +hy, (c110, c010, c011, c111), col),                  # Left (+Y)
            ((-by[0], -by[1], -by[2]), +hy, (c000, c100, c101, c001), col),  # Right (-Y)
        ]

        for n, h_ext, quad, fcol in faces:
            # Face visible if dot(cam - face_center, normal) > 0
            dot_c = (vx - n[0] * h_ext) * n[0] + (vy - n[1] * h_ext) * n[1] + (vz - n[2] * h_ext) * n[2]
            if dot_c > 0.0:
                r, g, b = _shade_color(fcol, n[0], n[1], n[2], ambient=0.42)
                self.queue_quad_3d(quad[0], quad[1], quad[2], quad[3], (r, g, b), shade=False)

    def queue_3d_beam(self, p0, p1, radius_mm, col, a=255, depth_bias=-8.0):
        """Render a thick perspective-scaled 3D limb strut (2 triangles, blazingly fast)."""
        seg = self._project_clipped_line(p0, p1)
        if not seg:
            return
        x0, y0, z0, x1, y1, z1 = seg
        dx = x1 - x0
        dy = y1 - y0
        plen = math.hypot(dx, dy)
        if plen < 0.4:
            return
        nx = -dy / plen
        ny = dx / plen

        f = self._eff_fov
        w0 = max(1.4, (radius_mm * f) / z0)
        w1 = max(1.4, (radius_mm * f) / z1)

        ax0, ay0 = x0 + nx * w0, y0 + ny * w0
        bx0, by0 = x0 - nx * w0, y0 - ny * w0
        ax1, ay1 = x1 + nx * w1, y1 + ny * w1
        bx1, by1 = x1 - nx * w1, y1 - ny * w1

        depth = (z0 + z1) * 0.5 + depth_bias
        r, g, b = col
        # Subtle highlight & shadow edge by splitting along the strut length
        r_hi = min(255, int(r * 1.12))
        g_hi = min(255, int(g * 1.12))
        b_hi = min(255, int(b * 1.12))
        r_lo = int(r * 0.78)
        g_lo = int(g * 0.78)
        b_lo = int(b * 0.78)

        self._queue_tri_screen(depth, ax0, ay0, ax1, ay1, bx1, by1, r_hi, g_hi, b_hi, a)
        self._queue_tri_screen(depth, ax0, ay0, bx1, by1, bx0, by0, r_lo, g_lo, b_lo, a)

    def queue_3d_joint(self, p, radius_mm, col, a=255, depth_bias=-12.0):
        """Render a crisp 6-sided perspective-scaled 3D sphere/joint cap."""
        pr = self.project(*p)
        if not pr:
            return
        sx, sy, cz = pr
        rad = max(2.0, (radius_mm * self._eff_fov) / cz)
        depth = cz + depth_bias
        r, g, b = col
        # 6-vertex hexagon fan (4 triangles)
        pts = (
            (sx + rad, sy),
            (sx + rad * 0.5, sy - rad * 0.866),
            (sx - rad * 0.5, sy - rad * 0.866),
            (sx - rad, sy),
            (sx - rad * 0.5, sy + rad * 0.866),
            (sx + rad * 0.5, sy + rad * 0.866),
        )
        self._queue_tri_screen(depth, pts[0][0], pts[0][1], pts[1][0], pts[1][1], pts[2][0], pts[2][1], r, g, b, a)
        self._queue_tri_screen(depth, pts[0][0], pts[0][1], pts[2][0], pts[2][1], pts[3][0], pts[3][1], r, g, b, a)
        self._queue_tri_screen(depth, pts[0][0], pts[0][1], pts[3][0], pts[3][1], pts[4][0], pts[4][1], int(r * 0.82), int(g * 0.82), int(b * 0.82), a)
        self._queue_tri_screen(depth, pts[0][0], pts[0][1], pts[4][0], pts[4][1], pts[5][0], pts[5][1], int(r * 0.72), int(g * 0.72), int(b * 0.72), a)

    def _draw_sky_and_floor(self):
        # Compute screen Y of the infinite horizon line inside active viewport
        fx, fy, fz = self.cam.fwd
        ux, uy, uz = self.cam.up
        h_len = math.hypot(fx, fy)
        x0, y0 = self.vp_x, self.vp_y
        x1, y1 = self.vp_x + self.vp_w, self.vp_y + self.vp_h

        if h_len < 1e-4:
            horizon_y = (y0 - 60.0) if fz < 0.0 else (y1 + 60.0)
        else:
            hz_cam = h_len
            hy_cam = (fx * ux + fy * uy) / h_len
            horizon_y = self.CY - (hy_cam / hz_cam) * self._eff_fov

        hy = max(y0 - 20.0, min(y1 + 20.0, horizon_y))

        # Sky gradient (deep midnight blue -> neon twilight horizon)
        if hy > y0:
            mid_y = y0 + (hy - y0) * 0.62
            self._flush_grad_quad(x0, y0, x1, mid_y, (7, 11, 26, 255), (17, 28, 58, 255))
            self._flush_grad_quad(x0, mid_y, x1, min(y1, hy + 2.0), (17, 28, 58, 255), (36, 62, 108, 255))
        # Floor gradient (horizon mist -> deep dark robotics lab floor)
        if hy < y1:
            self._flush_grad_quad(x0, max(y0, hy), x1, y1, (22, 35, 62, 255), (10, 15, 28, 255))

        return hy

    def _draw_horizon_mountains(self, world):
        """Render distant low-poly horizon skyline peaks."""
        cx, cy = self.cam.pos[0], self.cam.pos[1]
        for ang, span, h, dist, col in world.mountains:
            a_l = ang - span * 0.5
            a_r = ang + span * 0.5
            p_l = (cx + math.cos(a_l) * dist, cy + math.sin(a_l) * dist, -20.0)
            p_r = (cx + math.cos(a_r) * dist, cy + math.sin(a_r) * dist, -20.0)
            p_top = (cx + math.cos(ang) * dist, cy + math.sin(ang) * dist, h)
            self.queue_tri_3d(p_l, p_r, p_top, col, a=255, shade=False, depth_bias=4000.0)

    def _draw_ground_grid(self, robot, world):
        """Draw crisp perspective floor grid + arena perimeter + spawn pad."""
        step = 400.0
        half_span = 3600.0
        base_x = math.floor(robot.world_x / step) * step
        base_y = math.floor(robot.world_y / step) * step

        lim = world.ARENA_HALF
        min_x = max(-lim, base_x - half_span)
        max_x = min(lim, base_x + half_span)
        min_y = max(-lim, base_y - half_span)
        max_y = min(lim, base_y + half_span)

        set_col = self.gfx.set_color
        draw_line = sdl.SDL_RenderDrawLine
        rend = self.rend

        # X-parallel grid lines
        y = min_y
        while y <= max_y + 1.0:
            is_major = (abs(y) < 1.0) or (abs(y % 1200.0) < 1.0)
            dist_f = abs(y - robot.world_y) / half_span
            fade = max(0.22, 1.0 - dist_f * 0.72)
            if abs(y) < 1.0:
                set_col(int(36 * fade), int(120 * fade), int(150 * fade), 255)
            elif is_major:
                set_col(int(36 * fade), int(62 * fade), int(102 * fade), 255)
            else:
                set_col(int(24 * fade), int(40 * fade), int(68 * fade), 255)

            seg = self._project_clipped_line((min_x, y, 0.0), (max_x, y, 0.0))
            if seg:
                draw_line(rend, int(seg[0]), int(seg[1]), int(seg[3]), int(seg[4]))
            y += step

        # Y-parallel grid lines
        x = min_x
        while x <= max_x + 1.0:
            is_major = (abs(x) < 1.0) or (abs(x % 1200.0) < 1.0)
            dist_f = abs(x - robot.world_x) / half_span
            fade = max(0.22, 1.0 - dist_f * 0.72)
            if abs(x) < 1.0:
                set_col(int(120 * fade), int(64 * fade), int(130 * fade), 255)
            elif is_major:
                set_col(int(36 * fade), int(62 * fade), int(102 * fade), 255)
            else:
                set_col(int(24 * fade), int(40 * fade), int(68 * fade), 255)

            seg = self._project_clipped_line((x, min_y, 0.0), (x, max_y, 0.0))
            if seg:
                draw_line(rend, int(seg[0]), int(seg[1]), int(seg[3]), int(seg[4]))
            x += step

        # Arena boundary glowing border
        set_col(0, 185, 225, 255)
        corners = [(-lim, -lim, 2.0), (lim, -lim, 2.0), (lim, lim, 2.0), (-lim, lim, 2.0)]
        for i in range(4):
            seg = self._project_clipped_line(corners[i], corners[(i + 1) % 4])
            if seg:
                draw_line(rend, int(seg[0]), int(seg[1]), int(seg[3]), int(seg[4]))

        # Glowing Spawn Pad at (0, 0) (pushed cleanly behind shadows & support polygons!)
        pad = 260.0
        self.queue_quad_3d(
            (-pad, -pad, 1.0), (pad, -pad, 1.0), (pad, pad, 1.0), (-pad, pad, 1.0),
            (18, 44, 72), a=200, shade=False, depth_bias=160.0
        )
        p_in = 195.0
        self.queue_quad_3d(
            (-p_in, -p_in, 1.5), (p_in, -p_in, 1.5), (p_in, p_in, 1.5), (-p_in, p_in, 1.5),
            (0, 145, 180), a=150, shade=False, depth_bias=145.0
        )

    def _draw_world_props(self, world):
        # 1. Traversable Ramp + Elevated Deck (subdivided + pushed behind robot in depth sort!)
        r = world.ramp
        x0, x1, x2, x3 = r["x0"], r["x1"], r["x2"], r["x3"]
        hw = r["half_w"]
        h = r["height"]
        sw = 42.0
        ramp_bias = 180.0
        stripe_bias = 165.0

        def draw_ramp_strip(xa, za, xb, zb, deck_col, stripe_col, segs=3):
            for k in range(segs):
                t0 = k / float(segs)
                t1 = (k + 1) / float(segs)
                px0 = xa + (xb - xa) * t0
                pz0 = za + (zb - za) * t0
                px1 = xa + (xb - xa) * t1
                pz1 = za + (zb - za) * t1
                self.queue_quad_3d(
                    (px0, -hw, pz0), (px1, -hw, pz1), (px1, hw, pz1), (px0, hw, pz0),
                    deck_col, depth_bias=ramp_bias,
                )
                self.queue_quad_3d(
                    (px0, -sw, pz0 + 2.0), (px1, -sw, pz1 + 2.0), (px1, sw, pz1 + 2.0), (px0, sw, pz0 + 2.0),
                    stripe_col, shade=False, depth_bias=stripe_bias,
                )

        draw_ramp_strip(x0, 1.0, x1, h, (46, 82, 128), (0, 200, 235), segs=4)
        draw_ramp_strip(x1, h, x2, h, (58, 108, 158), (0, 230, 255), segs=3)
        draw_ramp_strip(x2, h, x3, 1.0, (46, 82, 128), (0, 200, 235), segs=4)

        # Ramp side walls
        for sy in (-hw, hw):
            self.queue_tri_3d((x0, sy, 0.0), (x1, sy, 0.0), (x1, sy, h), (30, 44, 74), depth_bias=ramp_bias + 15.0)
            self.queue_quad_3d((x1, sy, 0.0), (x2, sy, 0.0), (x2, sy, h), (x1, sy, h), (34, 52, 86), depth_bias=ramp_bias + 15.0)
            self.queue_tri_3d((x2, sy, 0.0), (x3, sy, 0.0), (x2, sy, h), (30, 44, 74), depth_bias=ramp_bias + 15.0)

        # 2. Neon Archway Gates
        for g in world.gates:
            gx, gy, gz = g["x"], g["y"], g["z"]
            cy = math.cos(g["yaw"])
            sy = math.sin(g["yaw"])
            half_w = g["w"] * 0.5
            gh = g["h"]
            col = g["color"]
            if g["passed"]:
                col = (0, 230, 118)
            if g["flash"] > 0.0:
                f = g["flash"]
                col = (
                    min(255, int(col[0] + (255 - col[0]) * f)),
                    min(255, int(col[1] + (255 - col[1]) * f)),
                    min(255, int(col[2] + (255 - col[2]) * f)),
                )

            # Left & Right gate posts (aligned perpendicular to gate yaw)
            lx, ly = gx - sy * half_w, gy + cy * half_w
            rx, ry = gx + sy * half_w, gy - cy * half_w
            pr = 34.0
            self.queue_box_aabb(lx - pr, ly - pr, gz, lx + pr, ly + pr, gz + gh, (42, 54, 82), top_col=col)
            self.queue_box_aabb(rx - pr, ry - pr, gz, rx + pr, ry + pr, gz + gh, (42, 54, 82), top_col=col)
            # Glowing top crossbar beam + vertical neon strips
            self.queue_3d_beam((lx, ly, gz + gh - 16.0), (rx, ry, gz + gh - 16.0), 26.0, col, depth_bias=-10.0)
            self.queue_3d_beam((lx, ly, gz + 20.0), (lx, ly, gz + gh - 16.0), 12.0, col, depth_bias=-12.0)
            self.queue_3d_beam((rx, ry, gz + 20.0), (rx, ry, gz + gh - 16.0), 12.0, col, depth_bias=-12.0)

        # 3. Slalom Cones (4-sided bright orange/amber 3D pyramids + white base)
        for cx, cy, rad, ch in world.cones:
            base = (
                (cx - rad, cy - rad, 2.0),
                (cx + rad, cy - rad, 2.0),
                (cx + rad, cy + rad, 2.0),
                (cx - rad, cy + rad, 2.0),
            )
            apex = (cx, cy, ch)
            self.queue_quad_3d(base[0], base[1], base[2], base[3], (225, 232, 245), shade=False, depth_bias=10.0)
            for k in range(4):
                self.queue_tri_3d(base[k], base[(k + 1) % 4], apex, (255, 118, 24))

        # 4. Tech Crates
        for cx, cy, hx, hy, ch, col in world.crates:
            top = (min(255, col[0] + 35), min(255, col[1] + 45), min(255, col[2] + 55))
            self.queue_box_aabb(cx - hx, cy - hy, 0.0, cx + hx, cy + hy, ch, col, top_col=top)

        # 5. Perimeter Beacon Pylons
        for px, py in world.pylons:
            self.queue_3d_beam((px, py, 0.0), (px, py, 420.0), 22.0, (44, 58, 92))
            self.queue_3d_joint((px, py, 440.0), 34.0, (0, 229, 255))

        # 6. Footprints on floor
        for fx, fy, fz, age, max_age, col in world.footprints:
            a = int(175 * max(0.0, 1.0 - age / max_age))
            if a < 10:
                continue
            r = 14.0
            self.queue_quad_3d(
                (fx - r, fy - r, fz), (fx + r, fy - r, fz), (fx + r, fy + r, fz), (fx - r, fy + r, fz),
                col, a=a, shade=False, depth_bias=90.0
            )

        # 7. Dust Particles
        for px, py, pz, _vx, _vy, _vz, age, max_age, sz, col in world.particles:
            t = age / max_age
            a = int(185 * max(0.0, 1.0 - t))
            if a < 12:
                continue
            self.queue_3d_joint((px, py, pz), sz * (0.6 + 0.8 * t), col, a=a, depth_bias=-15.0)

    def _draw_robot(self, robot):
        bx, by, bz, origin = robot.body_matrix
        cfg = robot.cfg
        hl = cfg["bodyL"] * 0.5
        hw = cfg["bodyW"] * 0.5
        hh = cfg["bodyH"] * 0.5
        scale = 1.0 if cfg["name"] == "MG996R" else 0.74

        # Mode-reactive glowing accent color
        if not robot.armed or robot.mode == MODE_DISARMED:
            accent = (255, 68, 68)
        elif robot.airborne:
            accent = (255, 214, 0)
        elif robot.mode == MODE_DANCE or robot.dance_mode:
            accent = (232, 74, 255)
        elif robot.running_active:
            accent = (255, 165, 0)
        elif robot.mode == MODE_SLEEP:
            accent = (130, 110, 255)
        elif robot.mode == MODE_WALK:
            accent = (0, 230, 118)
        elif robot.mode == MODE_TROT:
            accent = (0, 229, 255)
        else:
            accent = (0, 210, 255)

        # 1. Soft Ground Contact Shadow directly beneath torso & feet
        gz = robot.ground_z + 2.5
        cy = math.cos(robot.yaw)
        sy = math.sin(robot.yaw)
        sh_l = hl * 1.12
        sh_w = hw * 1.25
        sh_alpha = max(35, int(135 - robot.jump_z * 0.35))

        def sh_pt(lx, ly):
            return (
                robot.world_x + lx * cy - ly * sy,
                robot.world_y + lx * sy + ly * cy,
                gz,
            )

        self.queue_quad_3d(
            sh_pt(-sh_l, -sh_w), sh_pt(sh_l, -sh_w), sh_pt(sh_l, sh_w), sh_pt(-sh_l, sh_w),
            (4, 8, 16), a=sh_alpha, shade=False, depth_bias=48.0
        )

        # 2. Color-Coded Support Polygon + 3D COG Plumb-Line & Stability Marker!
        if robot.cog_margin_mm < 0.0 and not robot.cog_stable:
            cog_col = (255, 72, 72)      # Red: COG outside support polygon -> TIPPING!
        elif robot.cog_margin_mm < 12.0:
            cog_col = (255, 196, 0)      # Amber: low stability margin near edge
        else:
            cog_col = (0, 230, 118)      # Emerald: safely balanced inside support polygon

        poly = robot.support_poly
        if len(poly) >= 3 and robot.armed and robot.mode != MODE_SLEEP:
            poly_a = 115 if (self.cam.mode == CAM_TOP_DOWN or robot.dance_mode) else 58
            if len(poly) == 3:
                self.queue_tri_3d(poly[0], poly[1], poly[2], cog_col, a=poly_a, shade=False, depth_bias=30.0)
            elif len(poly) == 4:
                self.queue_quad_3d(poly[0], poly[1], poly[2], poly[3], cog_col, a=poly_a, shade=False, depth_bias=30.0)
            # Crisp support polygon outline edges
            for k in range(len(poly)):
                self.queue_3d_beam(poly[k], poly[(k + 1) % len(poly)], 2.8 * scale, cog_col, a=175, depth_bias=24.0)
        elif len(poly) == 2 and robot.armed and robot.mode != MODE_SLEEP:
            self.queue_3d_beam(poly[0], poly[1], 3.8 * scale, cog_col, a=190, depth_bias=24.0)

        # Vertical COG Plumb-Line from 3D COG inside/below chassis straight down to ground projection!
        if robot.armed and robot.mode != MODE_SLEEP:
            cw = robot.cog_world
            cg = robot.cog_ground
            self.queue_3d_beam(cw, cg, 2.6 * scale, cog_col, a=215, depth_bias=-16.0)
            # Ground COG target marker (outer ring + bright inner core)
            self.queue_3d_joint(cg, 12.0 * scale, cog_col, a=235, depth_bias=-18.0)
            self.queue_3d_joint(cg, 5.5 * scale, (255, 255, 255), a=255, depth_bias=-20.0)
            # 3D COG core sphere attached to battery/chassis mass center
            self.queue_3d_joint(cw, 9.5 * scale, (255, 224, 64), a=255, depth_bias=-19.0)

        # 3. Shaded 3D Torso Chassis
        # Main sleek gunmetal aluminum body (lifted ambient so side profiles read cleanly!)
        self.queue_oriented_box(
            origin, bx, by, bz,
            hl * 1.06, hw * 0.88, hh,
            col=(68, 86, 122),
            top_col=(90, 112, 154),
            front_col=(44, 58, 86),
        )
        # Glowing side trim rails along Left & Right chassis flanks
        for side_s in (-1.0, 1.0):
            rail_a = robot.body_point_to_world(-hl * 0.85, side_s * (hw * 0.89), 0.0)
            rail_b = robot.body_point_to_world(+hl * 0.85, side_s * (hw * 0.89), 0.0)
            self.queue_3d_beam(rail_a, rail_b, 4.2 * scale, accent, depth_bias=-4.0)
        # Sleek upper accent cowl / spine cover
        cowl_center = robot.body_point_to_world(-hl * 0.04, 0.0, hh + 7.5 * scale)
        self.queue_oriented_box(
            cowl_center, bx, by, bz,
            hl * 0.78, hw * 0.56, 8.0 * scale,
            col=(34, 44, 68),
            top_col=accent,
            front_col=accent,
        )
        # Front Sensor Head / Visor Plate (+X end)
        head_center = robot.body_point_to_world(hl * 1.14, 0.0, hh * 0.16)
        self.queue_oriented_box(
            head_center, bx, by, bz,
            18.0 * scale, hw * 0.68, hh * 0.66,
            col=(28, 36, 54),
            top_col=(56, 72, 104),
            front_col=(18, 24, 38),
        )
        # Twin Glowing Visor Eyes on the front faceplate!
        eye_x = hl * 1.14 + 20.0 * scale
        eye_y = hw * 0.34
        eye_z = hh * 0.22
        eye_r = 9.5 * scale
        self.queue_3d_joint(robot.body_point_to_world(eye_x, +eye_y, eye_z), eye_r, accent, depth_bias=-18.0)
        self.queue_3d_joint(robot.body_point_to_world(eye_x, -eye_y, eye_z), eye_r, accent, depth_bias=-18.0)

        # Physical LiPo Battery Pack drawn at the active COG mount location!
        # (Default BTM-CTR hangs centered under the belly just like the user's MG90S Mini!)
        bp_x, bp_y, bp_z = robot.cog_mount["bat_pos"]
        bat_center = robot.body_point_to_world(hl * bp_x, hw * bp_y, hh * bp_z)
        self.queue_oriented_box(
            bat_center, bx, by, bz,
            hl * 0.36, hw * 0.44, hh * 0.42,
            col=(32, 92, 178),
            top_col=(255, 204, 32),
            front_col=(255, 180, 0),
        )

        # Rear Tail Cap (-X end)
        tail_center = robot.body_point_to_world(-hl * 1.10, 0.0, hh * 0.10)
        self.queue_oriented_box(
            tail_center, bx, by, bz,
            12.0 * scale, hw * 0.50, hh * 0.50,
            col=(32, 40, 60),
            top_col=(80, 96, 128),
        )

        # 4. All 4 Articulated 3DOF + 4-Bar Parallel Linkage Legs!
        show_4bar_detail = True
        for i in range(4):
            leg = robot.world_legs[i]
            hip = leg["hip"]
            shoulder = leg["shoulder"]
            s2 = leg["s2"]
            horn_tip = leg["horn_tip"]
            knee = leg["knee"]
            cowbell = leg["cowbell"]
            foot = leg["foot"]
            in_swing = leg["in_swing"]

            # Foot ground contact shadow
            self.queue_3d_joint((foot[0], foot[1], gz + 1.0), 14.0 * scale, (6, 10, 20), a=110, depth_bias=32.0)

            # Hip Coxa Servo Hub & Coxa Link
            self.queue_3d_joint(hip, 13.0 * scale, (76, 92, 124), depth_bias=-6.0)
            self.queue_3d_beam(hip, shoulder, 8.5 * scale, (118, 134, 166), depth_bias=-7.0)

            # Shoulder S1 (Femur Servo) & S2 (Top Tibia Servo)
            self.queue_3d_joint(shoulder, 11.5 * scale, (0, 175, 225), depth_bias=-9.0)
            self.queue_3d_joint(s2, 9.0 * scale, (255, 196, 0), depth_bias=-10.0)

            # Primary Femur Link (vibrant cyan-cobalt)
            self.queue_3d_beam(shoulder, knee, 9.5 * scale, (36, 168, 240), depth_bias=-9.0)

            # Primary Tibia Link (sleek titanium-white)
            self.queue_3d_beam(knee, foot, 7.5 * scale, (215, 228, 245), depth_bias=-9.0)

            # 4-Bar Parallel Linkage Mechanism (Horn + Pushrod + Cowbell!)
            if show_4bar_detail:
                # Top Servo Horn (Gold)
                self.queue_3d_beam(s2, horn_tip, 5.2 * scale, (255, 210, 48), depth_bias=-11.0)
                # Pushrod connecting Horn Tip -> Cowbell Pin (Bright Coral-Orange)
                self.queue_3d_beam(horn_tip, cowbell, 4.2 * scale, (255, 108, 64), depth_bias=-11.0)
                # Cowbell Extension opposite Tibia across Knee (Magenta/Violet)
                self.queue_3d_beam(knee, cowbell, 5.6 * scale, (196, 92, 255), depth_bias=-10.0)
                self.queue_3d_joint(cowbell, 5.8 * scale, (224, 128, 255), depth_bias=-12.0)

            # Knee Joint Cap
            self.queue_3d_joint(knee, 9.0 * scale, (240, 245, 255), depth_bias=-11.0)

            # Glowing Foot Pad (Cyan when swinging in air, Emerald when planted, Gold in jump!)
            if robot.airborne:
                foot_col = (255, 214, 0)
            elif in_swing:
                foot_col = (0, 229, 255)
            elif not robot.armed:
                foot_col = (140, 150, 170)
            else:
                foot_col = (0, 230, 118)
            self.queue_3d_joint(foot, 10.5 * scale, foot_col, depth_bias=-13.0)

    def _flush_triangles(self):
        """Depth-sort queued triangles (back-to-front) and submit in ONE SDL_RenderGeometry call."""
        tris = self._tris
        if not tris:
            return
        # Farther camera-Z first (painter's algorithm)
        tris.sort(key=itemgetter(0), reverse=True)

        buf = self._vbuf
        pack = _VERT_STRUCT.pack_into
        off = 0
        for _d, x0, y0, x1, y1, x2, y2, r, g, b, a in tris:
            pack(buf, off, x0, y0, r, g, b, a, 0.0, 0.0)
            pack(buf, off + 20, x1, y1, r, g, b, a, 0.0, 0.0)
            pack(buf, off + 40, x2, y2, r, g, b, a, 0.0, 0.0)
            off += 60

        num_verts = len(tris) * 3
        sdl.SDL_RenderGeometry(self.rend, None, self._vptr, num_verts, None, 0)

    def render_scene(self, robot, world, simple_studio=False):
        """Full 3D scene pass: sky/floor -> ground grid -> sorted world + AskalBot triangles."""
        self.rend = self.gfx.rend
        self._tris.clear()

        clipped = (self.vp_x != 0.0 or self.vp_y != 0.0 or self.vp_w != float(SCREEN_W) or self.vp_h != float(SCREEN_H))
        if clipped:
            clip_rect = SDL_Rect(int(self.vp_x), int(self.vp_y), int(self.vp_w), int(self.vp_h))
            sdl.SDL_RenderSetClipRect(self.rend, ctypes.byref(clip_rect))

        # 1. Sky & Floor gradient
        self._draw_sky_and_floor()

        # 2. Perspective ground grid lines (drawn behind 3D objects)
        self._draw_ground_grid(robot, world)

        # 3. Queue distant horizon mountains, world props (optional), and full 3D AskalBot
        if not simple_studio:
            self._draw_horizon_mountains(world)
            self._draw_world_props(world)
        self._draw_robot(robot)

        # 4. Single batched GPU triangle submission!
        self._flush_triangles()

        if clipped:
            sdl.SDL_RenderSetClipRect(self.rend, None)

"""Procedural 3D robotics test park: traversable ramp, gates, cones, crates, footprints & dust."""

import math
import random


class World3D:
    """Explorable 3D arena (units in mm, +X=Fwd, +Y=Left, +Z=Up)."""

    ARENA_HALF = 4200.0

    def __init__(self):
        # Traversable central ramp + elevated platform
        # x in [900..1700] climbs 0->240, [1700..2300] flat at 240, [2300..3100] descends 240->0
        self.ramp = {
            "x0": 900.0,
            "x1": 1700.0,
            "x2": 2300.0,
            "x3": 3100.0,
            "half_w": 520.0,
            "height": 240.0,
        }

        # 3 Neon Archway Gates: {x, y, z, yaw, width, height, color, passed, flash}
        self.gates = [
            {
                "name": "START GATE",
                "x": 580.0,
                "y": 0.0,
                "z": 0.0,
                "yaw": 0.0,
                "w": 700.0,
                "h": 380.0,
                "color": (0, 229, 255),
                "passed": False,
                "flash": 0.0,
            },
            {
                "name": "RAMP APEX",
                "x": 2000.0,
                "y": 0.0,
                "z": 240.0,
                "yaw": 0.0,
                "w": 700.0,
                "h": 370.0,
                "color": (213, 0, 249),
                "passed": False,
                "flash": 0.0,
            },
            {
                "name": "SLALOM GATE",
                "x": -1100.0,
                "y": 1450.0,
                "z": 0.0,
                "yaw": math.pi * 0.5,
                "w": 700.0,
                "h": 380.0,
                "color": (0, 230, 118),
                "passed": False,
                "flash": 0.0,
            },
        ]
        self.gates_cleared = 0
        self.gate_event = None

        # Slalom Cones: (x, y, radius, height)
        self.cones = [
            (-500.0, 950.0, 75.0, 210.0),
            (-1050.0, 600.0, 75.0, 210.0),
            (-1600.0, 1050.0, 75.0, 210.0),
            (-650.0, -1050.0, 75.0, 210.0),
            (250.0, -1250.0, 75.0, 210.0),
            (1150.0, -1100.0, 75.0, 210.0),
        ]

        # Solid 3D Tech Crates / Pillars: (cx, cy, hx, hy, h, color)
        self.crates = [
            (-1500.0, -700.0, 220.0, 220.0, 320.0, (56, 78, 120)),
            (-1500.0, -220.0, 160.0, 160.0, 200.0, (70, 96, 144)),
            (2400.0, 1500.0, 240.0, 240.0, 380.0, (52, 86, 112)),
            (2400.0, -1500.0, 240.0, 240.0, 340.0, (82, 64, 122)),
            (-2600.0, 200.0, 260.0, 380.0, 460.0, (48, 66, 102)),
            (400.0, 1850.0, 220.0, 220.0, 290.0, (60, 92, 126)),
        ]

        # Perimeter glowing beacon pylons
        b = self.ARENA_HALF - 200.0
        self.pylons = [
            (b, b),
            (b, -b),
            (-b, b),
            (-b, -b),
            (b, 0.0),
            (-b, 0.0),
            (0.0, b),
            (0.0, -b),
        ]

        # Distant low-poly horizon mountain ring (angle, half_ang, height, dist, color)
        self.mountains = []
        rng = random.Random(42)
        n_peaks = 18
        for i in range(n_peaks):
            ang = (i / float(n_peaks)) * 2.0 * math.pi + rng.uniform(-0.1, 0.1)
            span = rng.uniform(0.24, 0.42)
            h = rng.uniform(950.0, 2450.0)
            dist = rng.uniform(8600.0, 10200.0)
            shade = rng.randint(18, 34)
            self.mountains.append((ang, span, h, dist, (shade, shade + 10, shade + 30)))

        # Dynamic visual effects (bounded lists for zero GC spikes)
        # Footprints: [x, y, z, age, max_age, color]
        self.footprints = []
        # Dust puffs: [x, y, z, vx, vy, vz, age, max_age, size, color]
        self.particles = []

    def get_ground_info(self, x, y, yaw):
        """Return (ground_z, slope_pitch_rad, slope_roll_rad) in robot heading frame."""
        r = self.ramp
        if abs(y) <= r["half_w"] and r["x0"] <= x <= r["x3"]:
            if x < r["x1"]:
                t = (x - r["x0"]) / (r["x1"] - r["x0"])
                gz = t * r["height"]
                dz_dx = r["height"] / (r["x1"] - r["x0"])
            elif x <= r["x2"]:
                gz = r["height"]
                dz_dx = 0.0
            else:
                t = (r["x3"] - x) / (r["x3"] - r["x2"])
                gz = t * r["height"]
                dz_dx = -r["height"] / (r["x3"] - r["x2"])

            # Project world slope (dz_dx, 0) onto robot forward & left axes
            # Forward = (cos(yaw), sin(yaw)), Left = (-sin(yaw), cos(yaw))
            # Positive pitch tilts head UP (+Z), matching positive slope along forward
            slope_fwd = dz_dx * math.cos(yaw)
            slope_left = dz_dx * (-math.sin(yaw))
            # Positive roll lifts Left side (+Z) relative to Right side
            return gz, math.atan(slope_fwd), math.atan(slope_left)

        return 0.0, 0.0, 0.0

    def resolve_collision(self, old_x, old_y, new_x, new_y, radius):
        """Clamp robot inside arena bounds and slide smoothly around solid crates & cones."""
        lim = self.ARENA_HALF - radius
        x = max(-lim, min(lim, new_x))
        y = max(-lim, min(lim, new_y))

        # Soft block against ramp side walls if trying to enter sideways while at ground level
        r = self.ramp
        old_on_ramp = abs(old_y) <= r["half_w"] and r["x0"] <= old_x <= r["x3"]
        if not old_on_ramp and (r["x0"] + 120.0 < x < r["x3"] - 120.0):
            if abs(y) < r["half_w"] + radius * 0.65:
                # Push back outside side wall of the elevated deck
                y = (r["half_w"] + radius * 0.65) if old_y >= 0.0 else -(r["half_w"] + radius * 0.65)

        # Crate AABB collision
        for cx, cy, hx, hy, _h, _col in self.crates:
            ex = hx + radius * 0.85
            ey = hy + radius * 0.85
            dx = x - cx
            dy = y - cy
            if abs(dx) < ex and abs(dy) < ey:
                ox = ex - abs(dx)
                oy = ey - abs(dy)
                if ox < oy:
                    x = cx + (ex if dx >= 0.0 else -ex)
                else:
                    y = cy + (ey if dy >= 0.0 else -ey)

        # Slalom cone circle collision
        for cx, cy, cr, _ch in self.cones:
            dx = x - cx
            dy = y - cy
            min_d = cr + radius * 0.72
            d2 = dx * dx + dy * dy
            if 1e-4 < d2 < min_d * min_d:
                d = math.sqrt(d2)
                x = cx + (dx / d) * min_d
                y = cy + (dy / d) * min_d

        return x, y

    def spawn_footprint(self, x, y, z, is_run=False):
        col = (255, 196, 0) if is_run else (0, 229, 255)
        self.footprints.append([x, y, z + 2.0, 0.0, 2.2, col])
        if len(self.footprints) > 32:
            self.footprints.pop(0)

    def spawn_dust(self, x, y, z, count=3, burst=1.0, col=(185, 210, 240)):
        for _ in range(count):
            ang = random.uniform(0.0, 2.0 * math.pi)
            spd = random.uniform(70.0, 240.0) * burst
            vz = random.uniform(80.0, 260.0) * burst
            self.particles.append([
                x + random.uniform(-16.0, 16.0),
                y + random.uniform(-16.0, 16.0),
                z + 8.0,
                math.cos(ang) * spd,
                math.sin(ang) * spd,
                vz,
                0.0,
                random.uniform(0.32, 0.60),
                random.uniform(14.0, 26.0) * burst,
                col,
            ])
        if len(self.particles) > 28:
            del self.particles[:-28]

    def update(self, dt, robot_x, robot_y, robot_z):
        """Update gate triggers, footprints, and dust particles."""
        self.gate_event = None

        # Check gate pass-through
        for g in self.gates:
            if g["flash"] > 0.0:
                g["flash"] = max(0.0, g["flash"] - dt * 1.4)
            dx = robot_x - g["x"]
            dy = robot_y - g["y"]
            dz = abs(robot_z - g["z"])
            if dz < 320.0 and (dx * dx + dy * dy) < (g["w"] * 0.42) ** 2:
                if not g["passed"]:
                    g["passed"] = True
                    g["flash"] = 1.0
                    self.gates_cleared += 1
                    self.gate_event = g["name"]
                elif g["flash"] <= 0.01:
                    g["flash"] = 0.45

        # Age footprints
        alive_fp = []
        for fp in self.footprints:
            fp[3] += dt
            if fp[3] < fp[4]:
                alive_fp.append(fp)
        self.footprints = alive_fp

        # Update dust particles
        alive_p = []
        for p in self.particles:
            p[6] += dt
            if p[6] < p[7]:
                p[0] += p[3] * dt
                p[1] += p[4] * dt
                p[2] += p[5] * dt
                p[5] -= 620.0 * dt
                if p[2] < 4.0:
                    p[2] = 4.0
                    p[5] = 0.0
                alive_p.append(p)
        self.particles = alive_p

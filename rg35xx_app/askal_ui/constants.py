"""Shared constants, button mappings, and pure math helpers for AskalBot UI."""

import math

SCREEN_W = 640
SCREEN_H = 480

# Chassis dimensions (mm) for Car-Like Turning Radius R display
BODY_LENGTH = 243.0
BODY_WIDTH = 133.2

DISCOVERY_UDP_PORT = 4210
CONFIG_CACHE_PATH = "/mnt/mmc/askalbot_last_ip.json"
CTRL_ID_CACHE_PATH = "/mnt/mmc/askalbot_ctrl_id.json"

# Exact RG35XX H muOS-Keys button indices
BTN_MAP = {
    1: "VOL-",
    2: "VOL+",
    3: "A",
    4: "B",
    5: "Y",
    6: "X",
    7: "L1",
    8: "R1",
    9: "SELECT",
    10: "START",
    11: "F",
    12: "L3",
    13: "L2",
    14: "R2",
    15: "R3",
}

CURVE_NAMES = [
    "0: LINEAR (Sine Z)",
    "1: SMOOTHSTEP",
    "2: HALF-CIRCLE",
    "3: 9G SNAP-ARCH",
    "4: HIGH-ARCH (Spot)",
]


def eval_swing_curve(curve, s):
    """Evaluate normalized swing progress s in [0..1] into (s_horiz, z_arch)."""
    sin_pi = max(0.0, math.sin(s * math.pi))
    sx = s
    sz = sin_pi
    if curve == 1:
        sx = s * s * (3.0 - 2.0 * s)
        sz = sin_pi
    elif curve == 2:
        sx = 0.5 - 0.5 * math.cos(s * math.pi)
        sz = sin_pi
    elif curve == 3:
        if s < 0.15:
            sx = 0.0
        elif s > 0.85:
            sx = 1.0
        else:
            sx = (s - 0.15) / 0.70
        if s < 0.18:
            sz = s / 0.18
        elif s < 0.62:
            sz = 1.0
        else:
            sz = max(0.0, (1.0 - s) / 0.38)
    elif curve == 4:
        t = 2.0 * math.pi * s
        sx = s - math.sin(t) / (2.0 * math.pi)
        sz = math.sqrt(sin_pi)
    return sx, sz

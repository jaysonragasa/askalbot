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
    "0: LINEAR (Off)",
    "1: SMOOTHSTEP",
    "2: SINE IN-OUT",
    "3: QUINTIC (Snap)",
    "4: CYCLOID (Spot)",
]


def eval_swing_curve(curve, s):
    """Evaluate normalized swing progress s in [0..1] into (s_horiz, z_arch)."""
    sx = s
    sz = math.sin(s * math.pi)
    if curve == 1:
        sx = s * s * (3.0 - 2.0 * s)
        sz = sz * sz
    elif curve == 2:
        sx = 0.5 - 0.5 * math.cos(s * math.pi)
        sz = max(0.0, sz) ** 1.5
    elif curve == 3:
        sx = s * s * s * (s * (s * 6.0 - 15.0) + 10.0)
        sz = sz * sz * sz
    elif curve == 4:
        t = 2.0 * math.pi * s
        sx = s - math.sin(t) / (2.0 * math.pi)
        sz = 0.5 * (1.0 - math.cos(t))
    return sx, sz

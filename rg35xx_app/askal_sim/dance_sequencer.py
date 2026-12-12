"""Keyframe Dance / Pose Sequence Builder with Spot preset steps & SD card JSON storage."""

import os
import json
import math

from askal_ui.constants import eval_swing_curve

DANCE_SAVE_PATH = "/mnt/mmc/askal_sim_dances.json"
MAX_KEYFRAMES = 32


def make_pose(
    pitch=0.0,
    roll=0.0,
    yaw=0.0,
    shift_x=0.0,
    shift_y=0.0,
    z_off=0.0,
    lifts=None,
    foot_x=None,
    foot_y=None,
    duration_ms=500,
    curve=2,
    auto_skim=True,
    tag="",
):
    """Create a normalized dance keyframe dictionary (6-DOF body + per-leg 3D foot slide)."""
    def _vec4(v):
        arr = list(v) if v is not None else [0.0, 0.0, 0.0, 0.0]
        while len(arr) < 4:
            arr.append(0.0)
        return [round(float(x), 1) for x in arr[:4]]

    return {
        "pitch": round(float(pitch), 2),           # degrees (-18..+18)
        "roll": round(float(roll), 2),             # degrees (-18..+18)
        "yaw": round(float(yaw), 2),               # degrees (-20..+20) torso twist
        "shift_x": round(float(shift_x), 1),       # mm (-32..+32)
        "shift_y": round(float(shift_y), 1),       # mm (-28..+28)
        "z_off": round(float(z_off), 1),           # mm offset on initZ (-25..+35)
        "lifts": _vec4(lifts),                     # [FL, FR, RL, RR] vertical lift mm (0..65)
        "foot_x": _vec4(foot_x),                   # [FL, FR, RL, RR] fore/aft slide (+X fwd, mm)
        "foot_y": _vec4(foot_y),                   # [FL, FR, RL, RR] lateral slide (+Y left, mm)
        "duration_ms": int(max(150, min(2500, duration_ms))),
        "curve": int(max(0, min(4, curve))),
        "auto_skim": bool(auto_skim),              # auto 14mm skim-lift whenever foot_x/y slides!
        "tag": str(tag)[:12],
    }


# -----------------------------------------------------------------------------
# Reusable Spot-Style Choreographer Preset Steps (stampable into ANY slot!)
# -----------------------------------------------------------------------------
def _preset_side_shuffle():
    """Frozen-torso Spot Side Shuffle: alternating diagonal pairs skim-strafe Left/Right."""
    a = 24.0
    return [
        # Pair A (FL+RR) slides LEFT (+a) while Pair B (FR+RL) stays planted (-a)
        make_pose(foot_y=[a, -a, -a, a], duration_ms=420, curve=1, auto_skim=True, tag="SHF-L1"),
        # Pair B (FR+RL) slides LEFT (+a) while Pair A stays planted (+a)
        make_pose(foot_y=[a, a, a, a], duration_ms=420, curve=1, auto_skim=True, tag="SHF-L2"),
        # Pair A (FL+RR) slides RIGHT (-a) while Pair B stays planted (+a)
        make_pose(foot_y=[-a, a, a, -a], duration_ms=420, curve=1, auto_skim=True, tag="SHF-R1"),
        # Pair B (FR+RL) slides RIGHT (-a) while Pair A stays planted (-a)
        make_pose(foot_y=[-a, -a, -a, -a], duration_ms=420, curve=1, auto_skim=True, tag="SHF-R2"),
    ]


def _preset_scissor_slide():
    """Frozen-torso Spot Scissor / Moonwalk: diagonal pairs counter-slide fore/aft in place."""
    a = 26.0
    return [
        make_pose(foot_x=[a, a, a, a], duration_ms=430, curve=1, auto_skim=True, tag="SCI-1"),
        make_pose(foot_x=[a, -a, -a, a], duration_ms=430, curve=1, auto_skim=True, tag="SCI-2"),
        make_pose(foot_x=[-a, -a, -a, -a], duration_ms=430, curve=1, auto_skim=True, tag="SCI-3"),
        make_pose(foot_x=[-a, a, a, -a], duration_ms=430, curve=1, auto_skim=True, tag="SCI-4"),
    ]


def _preset_mirror_split():
    """Spot Mirror Pair Split: FRONT pair slides wide outward while REAR slides narrow + bounce."""
    w_out, w_in = 22.0, -5.0
    return [
        make_pose(z_off=8, foot_x=[8, 8, 0, 0], foot_y=[w_out, -w_out, w_in, -w_in], duration_ms=420, curve=2, auto_skim=True, tag="SPL-F"),
        make_pose(z_off=-6, foot_x=[8, 8, -8, -8], foot_y=[w_out, -w_out, w_out, -w_out], duration_ms=420, curve=2, auto_skim=True, tag="SPL-W"),
        make_pose(z_off=8, foot_x=[0, 0, -8, -8], foot_y=[w_in, -w_in, w_out, -w_out], duration_ms=420, curve=2, auto_skim=True, tag="SPL-R"),
        make_pose(z_off=0, foot_x=[0, 0, 0, 0], foot_y=[w_in, -w_in, w_in, -w_in], duration_ms=420, curve=2, auto_skim=True, tag="SPL-N"),
    ]


def _preset_spot_groove():
    """Spot Choreographer Groove: Side-shuffle + crisp Body Yaw twist + Roll & Beat Bounce."""
    a = 20.0
    return [
        make_pose(pitch=4, roll=-6, yaw=14, z_off=8, foot_x=[10, 0, 0, -10], foot_y=[a, -a, -a, a], duration_ms=440, curve=1, auto_skim=True, tag="GRV-1"),
        make_pose(pitch=-3, roll=4, yaw=8, z_off=-5, foot_x=[0, 10, -10, 0], foot_y=[a, a, a, a], duration_ms=440, curve=1, auto_skim=True, tag="GRV-2"),
        make_pose(pitch=4, roll=6, yaw=-14, z_off=8, foot_x=[-10, 0, 0, 10], foot_y=[-a, a, a, -a], duration_ms=440, curve=1, auto_skim=True, tag="GRV-3"),
        make_pose(pitch=-3, roll=-4, yaw=-8, z_off=-5, foot_x=[0, -10, 10, 0], foot_y=[-a, -a, -a, -a], duration_ms=440, curve=1, auto_skim=True, tag="GRV-4"),
    ]


def _preset_play_bow():
    """Playful deep bow + spring back."""
    return [
        make_pose(pitch=-14, roll=0, shift_x=-10, shift_y=0, z_off=20, duration_ms=480, curve=2, tag="BOW"),
        make_pose(pitch=0, roll=0, shift_x=0, shift_y=0, z_off=0, duration_ms=420, curve=2, tag="UP"),
    ]


def _preset_wave_paw():
    """Shift weight back-left and wave Front-Right paw twice."""
    return [
        make_pose(pitch=14, roll=-6, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 56, 0, 0], duration_ms=520, curve=2, tag="WV-1"),
        make_pose(pitch=16, roll=-10, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 36, 0, 0], duration_ms=290, curve=2, tag="WV-2"),
        make_pose(pitch=14, roll=-4, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 60, 0, 0], duration_ms=290, curve=2, tag="WV-3"),
        make_pose(pitch=0, roll=0, shift_x=0, shift_y=0, z_off=0, lifts=[0, 0, 0, 0], duration_ms=420, curve=2, tag="WV-0"),
    ]


PRESET_STEPS = [
    {"id": "shuffle", "name": "SIDE SHUFFLE",  "builder": _preset_side_shuffle},
    {"id": "scissor", "name": "SCISSOR SLIDE", "builder": _preset_scissor_slide},
    {"id": "mirror",  "name": "MIRROR SPLIT",  "builder": _preset_mirror_split},
    {"id": "groove",  "name": "SPOT GROOVE",   "builder": _preset_spot_groove},
    {"id": "bow",     "name": "PLAY BOW",      "builder": _preset_play_bow},
    {"id": "wave",    "name": "WAVE PAW",      "builder": _preset_wave_paw},
]


def _default_slots():
    return [
        {
            "name": "SPOT SHUFFLE",
            "frames": _preset_side_shuffle(),
        },
        {
            "name": "SCISSOR SLIDE",
            "frames": _preset_scissor_slide(),
        },
        {
            "name": "MIRROR SPLIT",
            "frames": _preset_mirror_split(),
        },
        {
            "name": "SPOT GROOVE",
            "frames": _preset_spot_groove(),
        },
        {
            "name": "HAPPY GROOVE",
            "frames": [
                make_pose(pitch=0, roll=0, shift_x=0, shift_y=0, z_off=0, duration_ms=350),
                make_pose(pitch=-6, roll=-12, shift_x=0, shift_y=-14, z_off=18, duration_ms=420),
                make_pose(pitch=8, roll=12, shift_x=0, shift_y=14, z_off=-8, duration_ms=420),
                make_pose(pitch=-14, roll=0, shift_x=-10, shift_y=0, z_off=20, duration_ms=520),
                make_pose(pitch=12, roll=-8, shift_x=8, shift_y=-10, z_off=-6, duration_ms=480),
                make_pose(pitch=10, roll=10, shift_x=-8, shift_y=14, z_off=0, lifts=[0, 52, 0, 0], duration_ms=520),
                make_pose(pitch=10, roll=-10, shift_x=-8, shift_y=-14, z_off=0, lifts=[52, 0, 0, 0], duration_ms=520),
                make_pose(pitch=0, roll=0, shift_x=0, shift_y=0, z_off=0, duration_ms=380),
            ],
        },
        {
            "name": "WAVE HELLO",
            "frames": [
                make_pose(pitch=0, roll=0, shift_x=0, shift_y=0, z_off=0, duration_ms=400),
                make_pose(pitch=14, roll=-6, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 58, 0, 0], duration_ms=550),
                make_pose(pitch=16, roll=-10, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 38, 0, 0], duration_ms=300),
                make_pose(pitch=14, roll=-4, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 62, 0, 0], duration_ms=300),
                make_pose(pitch=16, roll=-10, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 38, 0, 0], duration_ms=300),
                make_pose(pitch=14, roll=-4, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 62, 0, 0], duration_ms=300),
                make_pose(pitch=-14, roll=0, shift_x=-8, shift_y=0, z_off=20, duration_ms=550),
                make_pose(pitch=0, roll=0, shift_x=0, shift_y=0, z_off=0, duration_ms=450),
            ],
        },
        {
            "name": "CUSTOM 1",
            "frames": [],
        },
        {
            "name": "CUSTOM 2",
            "frames": [],
        },
    ]


class DanceSequencer:
    """Manages pose keyframe recording, Spot preset steps, Auto-Skim playback & JSON persistence."""

    def __init__(self, save_path=DANCE_SAVE_PATH):
        self.save_path = save_path
        self.slots = _default_slots()
        self.slot_idx = 0
        self.preset_idx = 0
        self.playing = False
        self.loop = True
        self.step_duration_ms = 450

        # Live playback cursor
        self.cur_idx = 0
        self.step_elapsed = 0.0

        self._load()

    def _normalize_frames(self, raw_frames):
        return [
            make_pose(
                pitch=fr.get("pitch", 0.0),
                roll=fr.get("roll", 0.0),
                yaw=fr.get("yaw", 0.0),
                shift_x=fr.get("shift_x", 0.0),
                shift_y=fr.get("shift_y", 0.0),
                z_off=fr.get("z_off", 0.0),
                lifts=fr.get("lifts", [0, 0, 0, 0]),
                foot_x=fr.get("foot_x", [0, 0, 0, 0]),
                foot_y=fr.get("foot_y", [0, 0, 0, 0]),
                duration_ms=fr.get("duration_ms", 450),
                curve=fr.get("curve", 2),
                auto_skim=fr.get("auto_skim", True),
                tag=fr.get("tag", ""),
            )
            for fr in raw_frames[:MAX_KEYFRAMES]
        ]

    def _load(self):
        try:
            if os.path.isfile(self.save_path):
                with open(self.save_path, "r") as f:
                    data = json.load(f)
                if isinstance(data, list) and len(data) >= 2:
                    # Merge by slot name so new Spot preset slots appear alongside saved CUSTOM slots!
                    by_name = {s["name"]: idx for idx, s in enumerate(self.slots)}
                    for s in data:
                        if not isinstance(s, dict) or not isinstance(s.get("frames"), list):
                            continue
                        sname = str(s.get("name", ""))[:16]
                        if sname in by_name:
                            # Keep upgraded Spot defaults if saved copy was empty, otherwise preserve user edits
                            if s["frames"] or sname.startswith("CUSTOM"):
                                self.slots[by_name[sname]]["frames"] = self._normalize_frames(s["frames"])
        except Exception:
            pass

    def save(self):
        try:
            with open(self.save_path, "w") as f:
                json.dump(self.slots, f, indent=2)
        except Exception:
            pass

    @property
    def active_slot(self):
        return self.slots[self.slot_idx]

    @property
    def frames(self):
        return self.active_slot["frames"]

    @property
    def slot_name(self):
        return self.active_slot["name"]

    @property
    def active_preset(self):
        return PRESET_STEPS[self.preset_idx % len(PRESET_STEPS)]

    def cycle_preset(self, delta=1):
        self.preset_idx = (self.preset_idx + delta) % len(PRESET_STEPS)
        return self.active_preset["name"]

    def append_preset_step(self, preset_idx=None):
        """Append all keyframes of the selected Spot preset step into the active slot!"""
        p = PRESET_STEPS[(self.preset_idx if preset_idx is None else preset_idx) % len(PRESET_STEPS)]
        new_frames = p["builder"]()
        avail = MAX_KEYFRAMES - len(self.frames)
        if avail <= 0:
            return 0, p["name"]
        to_add = new_frames[:avail]
        self.playing = False
        self.frames.extend(to_add)
        self.cur_idx = len(self.frames) - 1
        self.save()
        return len(to_add), p["name"]

    def cycle_slot(self):
        self.playing = False
        self.cur_idx = 0
        self.step_elapsed = 0.0
        self.slot_idx = (self.slot_idx + 1) % len(self.slots)
        return self.slot_name

    def adjust_duration(self, delta_ms):
        self.step_duration_ms = int(max(200, min(1500, self.step_duration_ms + delta_ms)))
        return self.step_duration_ms

    def capture(self, pitch, roll, shift_x, shift_y, z_off, lifts, yaw=0.0, foot_x=None, foot_y=None):
        """Append a keyframe snapshot to the active slot and persist."""
        if len(self.frames) >= MAX_KEYFRAMES:
            return False
        fr = make_pose(
            pitch=pitch,
            roll=roll,
            yaw=yaw,
            shift_x=shift_x,
            shift_y=shift_y,
            z_off=z_off,
            lifts=lifts,
            foot_x=foot_x,
            foot_y=foot_y,
            duration_ms=self.step_duration_ms,
            curve=2,
            auto_skim=True,
        )
        self.frames.append(fr)
        self.cur_idx = len(self.frames) - 1
        self.save()
        return True

    def delete_last(self):
        if not self.frames:
            return False
        self.playing = False
        self.frames.pop()
        self.cur_idx = max(0, len(self.frames) - 1)
        self.step_elapsed = 0.0
        self.save()
        return True

    def clear_slot(self):
        self.playing = False
        self.frames.clear()
        self.cur_idx = 0
        self.step_elapsed = 0.0
        self.save()

    def toggle_play(self):
        if len(self.frames) < 2:
            self.playing = False
            return False
        self.playing = not self.playing
        if self.playing:
            self.cur_idx = 0
            self.step_elapsed = 0.0
        return self.playing

    def step_playback(self, dt):
        """Advance playback timer and return smoothly interpolated 6-DOF + 3D foot pose dict."""
        frames = self.frames
        if not self.playing or len(frames) < 2:
            return None

        n = len(frames)
        self.cur_idx %= n
        nxt_idx = (self.cur_idx + 1) % n
        src = frames[self.cur_idx]
        dst = frames[nxt_idx]

        dur_s = max(0.15, dst["duration_ms"] / 1000.0)
        self.step_elapsed += dt
        while self.step_elapsed >= dur_s:
            self.step_elapsed -= dur_s
            self.cur_idx += 1
            if self.cur_idx >= n:
                if self.loop:
                    self.cur_idx = 0
                else:
                    self.cur_idx = n - 1
                    self.playing = False
                    return dict(frames[-1])
            nxt_idx = (self.cur_idx + 1) % n
            src = frames[self.cur_idx]
            dst = frames[nxt_idx]
            dur_s = max(0.15, dst["duration_ms"] / 1000.0)

        u = max(0.0, min(1.0, self.step_elapsed / dur_s))
        # Crisp Spot rhythm: move during first 78% of beat, hold clean 22% settle when sliding!
        auto_skim = dst.get("auto_skim", True)
        src_fx = src.get("foot_x", [0.0, 0.0, 0.0, 0.0])
        dst_fx = dst.get("foot_x", [0.0, 0.0, 0.0, 0.0])
        src_fy = src.get("foot_y", [0.0, 0.0, 0.0, 0.0])
        dst_fy = dst.get("foot_y", [0.0, 0.0, 0.0, 0.0])
        any_slide = any(
            math.hypot(dst_fx[i] - src_fx[i], dst_fy[i] - src_fy[i]) > 3.5
            for i in range(4)
        )
        move_u = min(1.0, u / 0.78) if (auto_skim and any_slide) else u
        eased, _ = eval_swing_curve(dst.get("curve", 2), move_u)
        skim_arch = math.sin(move_u * math.pi) if (auto_skim and move_u < 1.0) else 0.0

        def lerp(a, b):
            return a + (b - a) * eased

        out_lifts = []
        for i in range(4):
            base_l = lerp(src["lifts"][i], dst["lifts"][i])
            if auto_skim and src["lifts"][i] < 4.0 and dst["lifts"][i] < 4.0:
                slide_dist = math.hypot(dst_fx[i] - src_fx[i], dst_fy[i] - src_fy[i])
                if slide_dist > 3.5:
                    # Auto 14mm skim-lift so the sliding foot glides cleanly without floor drag!
                    base_l = max(base_l, 14.0 * skim_arch)
            out_lifts.append(base_l)

        return {
            "pitch": lerp(src["pitch"], dst["pitch"]),
            "roll": lerp(src["roll"], dst["roll"]),
            "yaw": lerp(src.get("yaw", 0.0), dst.get("yaw", 0.0)),
            "shift_x": lerp(src["shift_x"], dst["shift_x"]),
            "shift_y": lerp(src["shift_y"], dst["shift_y"]),
            "z_off": lerp(src["z_off"], dst["z_off"]),
            "lifts": out_lifts,
            "foot_x": [lerp(src_fx[i], dst_fx[i]) for i in range(4)],
            "foot_y": [lerp(src_fy[i], dst_fy[i]) for i in range(4)],
        }

"""Keyframe Dance / Pose Sequence Builder with built-in routines & SD card JSON storage."""

import os
import json

from askal_ui.constants import eval_swing_curve

DANCE_SAVE_PATH = "/mnt/mmc/askal_sim_dances.json"


def make_pose(
    pitch=0.0,
    roll=0.0,
    shift_x=0.0,
    shift_y=0.0,
    z_off=0.0,
    lifts=None,
    duration_ms=500,
    curve=2,
):
    """Create a normalized dance keyframe dictionary."""
    lv = list(lifts) if lifts is not None else [0.0, 0.0, 0.0, 0.0]
    while len(lv) < 4:
        lv.append(0.0)
    return {
        "pitch": round(float(pitch), 2),       # degrees (-18..+18)
        "roll": round(float(roll), 2),         # degrees (-18..+18)
        "shift_x": round(float(shift_x), 1),   # mm (-32..+32)
        "shift_y": round(float(shift_y), 1),   # mm (-28..+28)
        "z_off": round(float(z_off), 1),       # mm offset on initZ (-25..+35)
        "lifts": [round(float(x), 1) for x in lv[:4]],  # [FL, FR, RL, RR] mm (0..65)
        "duration_ms": int(max(150, min(2500, duration_ms))),
        "curve": int(max(0, min(4, curve))),
    }


def _default_slots():
    return [
        {
            "name": "HAPPY GROOVE",
            "frames": [
                make_pose(pitch=0, roll=0, shift_x=0, shift_y=0, z_off=0, duration_ms=350),
                make_pose(pitch=-6, roll=-12, shift_x=0, shift_y=-14, z_off=18, duration_ms=420),
                make_pose(pitch=8, roll=12, shift_x=0, shift_y=14, z_off=-8, duration_ms=420),
                make_pose(pitch=-14, roll=0, shift_x=-10, shift_y=0, z_off=20, duration_ms=520),  # Play bow!
                make_pose(pitch=12, roll=-8, shift_x=8, shift_y=-10, z_off=-6, duration_ms=480),
                make_pose(pitch=10, roll=10, shift_x=-8, shift_y=14, z_off=0, lifts=[0, 52, 0, 0], duration_ms=520),  # Right paw pop!
                make_pose(pitch=10, roll=-10, shift_x=-8, shift_y=-14, z_off=0, lifts=[52, 0, 0, 0], duration_ms=520),  # Left paw pop!
                make_pose(pitch=0, roll=0, shift_x=0, shift_y=0, z_off=0, duration_ms=380),
            ],
        },
        {
            "name": "WAVE HELLO",
            "frames": [
                make_pose(pitch=0, roll=0, shift_x=0, shift_y=0, z_off=0, duration_ms=400),
                # Shift back-left & raise Front-Right paw to wave!
                make_pose(pitch=14, roll=-6, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 58, 0, 0], duration_ms=550),
                make_pose(pitch=16, roll=-10, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 38, 0, 0], duration_ms=300),
                make_pose(pitch=14, roll=-4, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 62, 0, 0], duration_ms=300),
                make_pose(pitch=16, roll=-10, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 38, 0, 0], duration_ms=300),
                make_pose(pitch=14, roll=-4, shift_x=-14, shift_y=14, z_off=6, lifts=[0, 62, 0, 0], duration_ms=300),
                make_pose(pitch=-14, roll=0, shift_x=-8, shift_y=0, z_off=20, duration_ms=550),  # Deep bow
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
    """Manages pose keyframe recording, smooth interpolation playback, and JSON persistence."""

    def __init__(self, save_path=DANCE_SAVE_PATH):
        self.save_path = save_path
        self.slots = _default_slots()
        self.slot_idx = 0
        self.playing = False
        self.loop = True
        self.step_duration_ms = 480

        # Live playback cursor
        self.cur_idx = 0
        self.step_elapsed = 0.0

        self._load()

    def _load(self):
        try:
            if os.path.isfile(self.save_path):
                with open(self.save_path, "r") as f:
                    data = json.load(f)
                if isinstance(data, list) and len(data) >= 2:
                    # Merge saved slots cleanly while keeping defaults if missing
                    for i, s in enumerate(data):
                        if i < len(self.slots) and isinstance(s, dict) and isinstance(s.get("frames"), list):
                            self.slots[i]["name"] = str(s.get("name", self.slots[i]["name"]))[:16]
                            self.slots[i]["frames"] = [
                                make_pose(
                                    pitch=fr.get("pitch", 0.0),
                                    roll=fr.get("roll", 0.0),
                                    shift_x=fr.get("shift_x", 0.0),
                                    shift_y=fr.get("shift_y", 0.0),
                                    z_off=fr.get("z_off", 0.0),
                                    lifts=fr.get("lifts", [0, 0, 0, 0]),
                                    duration_ms=fr.get("duration_ms", 480),
                                    curve=fr.get("curve", 2),
                                )
                                for fr in s["frames"][:32]
                            ]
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

    def cycle_slot(self):
        self.playing = False
        self.cur_idx = 0
        self.step_elapsed = 0.0
        self.slot_idx = (self.slot_idx + 1) % len(self.slots)
        return self.slot_name

    def adjust_duration(self, delta_ms):
        self.step_duration_ms = int(max(200, min(1500, self.step_duration_ms + delta_ms)))
        return self.step_duration_ms

    def capture(self, pitch, roll, shift_x, shift_y, z_off, lifts):
        """Append a keyframe snapshot to the active slot and persist."""
        if len(self.frames) >= 24:
            return False
        fr = make_pose(
            pitch=pitch,
            roll=roll,
            shift_x=shift_x,
            shift_y=shift_y,
            z_off=z_off,
            lifts=lifts,
            duration_ms=self.step_duration_ms,
            curve=2,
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
        """Advance playback timer and return smoothly interpolated pose dict (or None if stopped)."""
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
        eased, _ = eval_swing_curve(dst.get("curve", 2), u)

        def lerp(a, b):
            return a + (b - a) * eased

        return {
            "pitch": lerp(src["pitch"], dst["pitch"]),
            "roll": lerp(src["roll"], dst["roll"]),
            "shift_x": lerp(src["shift_x"], dst["shift_x"]),
            "shift_y": lerp(src["shift_y"], dst["shift_y"]),
            "z_off": lerp(src["z_off"], dst["z_off"]),
            "lifts": [lerp(src["lifts"][i], dst["lifts"][i]) for i in range(4)],
        }

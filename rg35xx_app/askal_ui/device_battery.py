"""Reads live handheld battery percentage and charging status from Linux sysfs (AXP2202)."""

import os
import time


class DeviceBattery:
    """Polls /sys/class/power_supply at a low cadence (every 3s) for zero render overhead."""

    POLL_INTERVAL_SEC = 3.0

    def __init__(self):
        self.sysfs_dir = self._find_battery_dir()
        self.percent = 100
        self.charging = False
        self.available = self.sysfs_dir is not None
        self._last_poll = 0.0
        self.refresh(force=True)

    @staticmethod
    def _find_battery_dir():
        candidates = [
            "/sys/class/power_supply/axp2202-battery",
            "/sys/class/power_supply/battery",
            "/sys/class/power_supply/BAT0",
            "/sys/class/power_supply/BAT1",
        ]
        for path in candidates:
            if os.path.isfile(os.path.join(path, "capacity")):
                return path
        base = "/sys/class/power_supply"
        if os.path.isdir(base):
            for entry in sorted(os.listdir(base)):
                full = os.path.join(base, entry)
                if os.path.isfile(os.path.join(full, "capacity")):
                    return full
        return None

    def refresh(self, force=False):
        if not self.available:
            return
        now = time.time()
        if not force and (now - self._last_poll) < self.POLL_INTERVAL_SEC:
            return
        self._last_poll = now

        try:
            with open(os.path.join(self.sysfs_dir, "capacity"), "r") as f:
                val = int(f.read().strip())
                self.percent = max(0, min(100, val))
        except Exception:
            pass

        try:
            with open(os.path.join(self.sysfs_dir, "status"), "r") as f:
                st = f.read().strip().lower()
                self.charging = st in ("charging", "full")
        except Exception:
            self.charging = False

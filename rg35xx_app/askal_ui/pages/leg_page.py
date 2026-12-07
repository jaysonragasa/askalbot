"""Page 3: LEG — Grouped Sub-Tabs for POSE | SPEED | CREEP | EASE."""

from .base import BasePage
from .pose_page import PosePage
from .speed_page import SpeedPage
from .creep_page import CreepPage
from .ease_page import EasePage
from ..constants import SCREEN_W


class LegPage(BasePage):
    title = "3. LEG"
    legend = "[L1/R1] Sub-Tab (POSE/SPEED/CREEP/EASE)  |  [L-Stick+A] Click/Drag  |  [D-Pad] Step  |  [Y] Slow-Mo"

    def __init__(self):
        self.sub_pages = [
            PosePage(),
            SpeedPage(),
            CreepPage(),
            EasePage(),
        ]
        self.sub_idx = 0

    @property
    def active_sub(self):
        return self.sub_pages[self.sub_idx]

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        if app.just_pressed("L1"):
            self.sub_idx = (self.sub_idx - 1) % len(self.sub_pages)
            app.sound.play_tick(1)
            return False
        if app.just_pressed("R1"):
            self.sub_idx = (self.sub_idx + 1) % len(self.sub_pages)
            app.sound.play_tick(2)
            return False
        return self.active_sub.handle_input(app, dt, dpad_ready, dx, dy)

    def render(self, app, gfx):
        # Clean sub-tab bar (y = 68..92)
        bar_x, bar_y, bar_w, bar_h = 14, 68, SCREEN_W - 28, 24
        n = len(self.sub_pages)
        gap = 6
        tab_w = (bar_w - gap * (n - 1)) // n
        for i, sp in enumerate(self.sub_pages):
            tx = bar_x + i * (tab_w + gap)
            gfx.draw_interactive_button(
                tx, bar_y, tab_w, bar_h, f"{sp.title}",
                active=(self.sub_idx == i),
                active_bg=(0, 210, 245),
                active_fg=(10, 14, 22),
                idle_bg=(22, 28, 44),
                font=gfx.font_small,
                on_click=lambda idx=i: setattr(self, "sub_idx", idx),
            )

        self.active_sub.render(app, gfx, top_y=98)

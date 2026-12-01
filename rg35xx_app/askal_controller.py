#!/usr/bin/env python3
"""
AskalBot RG35XX H Visual Controller & Input Tester for MustardOS (muOS)
Hardware-accelerated SDL2 + SDL2_ttf 640x480 interactive gamepad & joystick visualizer.

Exact Anbernic RG35XX H (muOS-Keys) Mapping:
- Face Buttons: A=b3 (East), B=b4 (South), Y=b5 (West), X=b6 (North)
- Shoulder/Triggers: L1=b7, R1=b8, L2=b13, R2=b14
- Center/Function: SELECT(PAUSE)=b9, START=b10, F(MENU)=b11
- Stick Clicks: L3=b12, R3=b15
- Volume: VOL-=b1, VOL+=b2
- D-Pad: Hat 0 (UP=1, RIGHT=2, DOWN=4, LEFT=8)
- Left Analog Stick: Axis 0 (LX), Axis 1 (LY)
- Right Analog Stick: Axis 2 (RX), Axis 3 (RY)

Hold [F + START] (or [SELECT + START]) for 1.0 second to exit back to muOS.
"""

import os
import sys
import time
import math
import ctypes

SCREEN_W = 640
SCREEN_H = 480

# -----------------------------------------------------------------------------
# CTypes SDL2 & SDL2_ttf Bindings
# -----------------------------------------------------------------------------
sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")


class SDL_Color(ctypes.Structure):
    _fields_ = [
        ("r", ctypes.c_uint8),
        ("g", ctypes.c_uint8),
        ("b", ctypes.c_uint8),
        ("a", ctypes.c_uint8),
    ]


class SDL_Rect(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("w", ctypes.c_int),
        ("h", ctypes.c_int),
    ]


sdl.SDL_Init.argtypes = [ctypes.c_uint32]
sdl.SDL_Init.restype = ctypes.c_int
sdl.SDL_Quit.restype = None

sdl.SDL_CreateWindow.argtypes = [
    ctypes.c_char_p,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_uint32,
]
sdl.SDL_CreateWindow.restype = ctypes.c_void_p
sdl.SDL_DestroyWindow.argtypes = [ctypes.c_void_p]

sdl.SDL_CreateRenderer.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
sdl.SDL_CreateRenderer.restype = ctypes.c_void_p
sdl.SDL_DestroyRenderer.argtypes = [ctypes.c_void_p]

sdl.SDL_SetRenderDrawColor.argtypes = [
    ctypes.c_void_p,
    ctypes.c_uint8,
    ctypes.c_uint8,
    ctypes.c_uint8,
    ctypes.c_uint8,
]
sdl.SDL_SetRenderDrawBlendMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_RenderClear.argtypes = [ctypes.c_void_p]
sdl.SDL_RenderFillRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawLine.argtypes = [
    ctypes.c_void_p,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
]
sdl.SDL_RenderCopy.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(SDL_Rect),
]
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]

sdl.SDL_CreateTextureFromSurface.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.restype = ctypes.c_void_p
sdl.SDL_DestroyTexture.argtypes = [ctypes.c_void_p]
sdl.SDL_FreeSurface.argtypes = [ctypes.c_void_p]

sdl.SDL_PollEvent.argtypes = [ctypes.c_void_p]
sdl.SDL_PollEvent.restype = ctypes.c_int
sdl.SDL_JoystickUpdate.argtypes = []
sdl.SDL_JoystickUpdate.restype = None

sdl.SDL_NumJoysticks.restype = ctypes.c_int
sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
sdl.SDL_JoystickClose.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickNumButtons.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickNumButtons.restype = ctypes.c_int
sdl.SDL_JoystickNumAxes.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickNumAxes.restype = ctypes.c_int
sdl.SDL_JoystickGetButton.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetButton.restype = ctypes.c_uint8
sdl.SDL_JoystickGetAxis.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetAxis.restype = ctypes.c_int16
sdl.SDL_JoystickGetHat.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetHat.restype = ctypes.c_uint8

ttf.TTF_Init.restype = ctypes.c_int
ttf.TTF_Quit.restype = None
ttf.TTF_OpenFont.argtypes = [ctypes.c_char_p, ctypes.c_int]
ttf.TTF_OpenFont.restype = ctypes.c_void_p
ttf.TTF_CloseFont.argtypes = [ctypes.c_void_p]
ttf.TTF_RenderUTF8_Blended.argtypes = [ctypes.c_void_p, ctypes.c_char_p, SDL_Color]
ttf.TTF_RenderUTF8_Blended.restype = ctypes.c_void_p
ttf.TTF_SizeUTF8.argtypes = [
    ctypes.c_void_p,
    ctypes.c_char_p,
    ctypes.POINTER(ctypes.c_int),
    ctypes.POINTER(ctypes.c_int),
]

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


class AskalControllerApp:
    def __init__(self):
        # 1. Initialize SDL2 (VIDEO | JOYSTICK) and SDL2_ttf
        sdl.SDL_Init(0x00000220)
        ttf.TTF_Init()

        # 2. Create 640x480 Window & Hardware Renderer
        self.win = sdl.SDL_CreateWindow(b"Input Tester", 0, 0, SCREEN_W, SCREEN_H, 0)
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002)  # ACCELERATED
        if not self.rend:
            self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000001)  # SOFTWARE
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 1)

        # 3. Load TrueType Fonts
        cand_sans = [
            "/mnt/mmc/MUOS/application/WiFi Manager/fonts/DejaVuSans.ttf",
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        cand_mono = [
            "/mnt/mmc/MUOS/application/WiFi Manager/fonts/DejaVuSansMono.ttf",
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]

        font_sans = b"/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf"
        for p in cand_sans:
            if os.path.exists(p):
                font_sans = p.encode("utf-8")
                break

        font_mono = b"/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSansMono.ttf"
        for p in cand_mono:
            if os.path.exists(p):
                font_mono = p.encode("utf-8")
                break

        self.font_title = ttf.TTF_OpenFont(font_sans, 16)
        self.font_btn = ttf.TTF_OpenFont(font_sans, 15)
        self.font_label = ttf.TTF_OpenFont(font_sans, 12)
        self.font_small = ttf.TTF_OpenFont(font_sans, 11)
        self.font_mono = ttf.TTF_OpenFont(font_mono, 12)

        # 4. Open Joystick (muOS-Keys)
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None

        # 5. Controller Live State
        self.running = True
        self.buttons = {
            "UP": False,
            "DOWN": False,
            "LEFT": False,
            "RIGHT": False,
            "A": False,
            "B": False,
            "X": False,
            "Y": False,
            "L1": False,
            "L2": False,
            "R1": False,
            "R2": False,
            "SELECT": False,
            "START": False,
            "F": False,
            "L3": False,
            "R3": False,
            "VOL-": False,
            "VOL+": False,
        }
        self.lx = 0.0
        self.ly = 0.0
        self.rx = 0.0
        self.ry = 0.0
        self.last_event_text = "Press any button or move any joystick"
        self.exit_hold_start = None

    # -------------------------------------------------------------------------
    # Drawing Primitives
    # -------------------------------------------------------------------------
    def set_color(self, r, g, b, a=255):
        sdl.SDL_SetRenderDrawColor(self.rend, int(r), int(g), int(b), int(a))

    def fill_rect(self, x, y, w, h, r, g, b, a=255):
        rect = SDL_Rect(int(x), int(y), int(w), int(h))
        self.set_color(r, g, b, a)
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(rect))

    def draw_rect(self, x, y, w, h, r, g, b, a=255, thickness=1):
        self.set_color(r, g, b, a)
        for i in range(thickness):
            rect = SDL_Rect(int(x + i), int(y + i), int(w - i * 2), int(h - i * 2))
            sdl.SDL_RenderDrawRect(self.rend, ctypes.byref(rect))

    def draw_line(self, x1, y1, x2, y2, r, g, b, a=255):
        self.set_color(r, g, b, a)
        sdl.SDL_RenderDrawLine(self.rend, int(x1), int(y1), int(x2), int(y2))

    def fill_circle(self, cx, cy, radius, r, g, b, a=255):
        self.set_color(r, g, b, a)
        rad = int(radius)
        r2 = rad * rad
        for dy in range(-rad, rad + 1):
            dx = int(math.isqrt(max(0, r2 - dy * dy)))
            rect = SDL_Rect(int(cx - dx), int(cy + dy), int(dx * 2 + 1), 1)
            sdl.SDL_RenderFillRect(self.rend, ctypes.byref(rect))

    def draw_circle(self, cx, cy, radius, r, g, b, a=255, thickness=2):
        self.set_color(r, g, b, a)
        r_out = int(radius)
        r_in = max(0, r_out - thickness)
        ro2 = r_out * r_out
        ri2 = r_in * r_in
        for dy in range(-r_out, r_out + 1):
            dx_out = int(math.isqrt(max(0, ro2 - dy * dy)))
            if abs(dy) <= r_in:
                dx_in = int(math.isqrt(max(0, ri2 - dy * dy)))
                r_left = SDL_Rect(int(cx - dx_out), int(cy + dy), int(dx_out - dx_in + 1), 1)
                r_right = SDL_Rect(int(cx + dx_in), int(cy + dy), int(dx_out - dx_in + 1), 1)
                sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r_left))
                sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r_right))
            else:
                r_full = SDL_Rect(int(cx - dx_out), int(cy + dy), int(dx_out * 2 + 1), 1)
                sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r_full))

    def render_text(self, text, x, y, font, r=255, g=255, b=255, align="left"):
        if not text or not font:
            return 0, 0
        w, h = ctypes.c_int(), ctypes.c_int()
        c_text = str(text).encode("utf-8")
        ttf.TTF_SizeUTF8(font, c_text, ctypes.byref(w), ctypes.byref(h))

        pos_x = int(x)
        pos_y = int(y)
        if align == "center":
            pos_x = int(x - w.value // 2)
        elif align == "right":
            pos_x = int(x - w.value)
        elif align == "center_both":
            pos_x = int(x - w.value // 2)
            pos_y = int(y - h.value // 2)

        col = SDL_Color(int(r), int(g), int(b), 255)
        surf = ttf.TTF_RenderUTF8_Blended(font, c_text, col)
        if surf:
            tex = sdl.SDL_CreateTextureFromSurface(self.rend, surf)
            sdl.SDL_FreeSurface(surf)
            if tex:
                dst = SDL_Rect(pos_x, pos_y, w.value, h.value)
                sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
                sdl.SDL_DestroyTexture(tex)
        return w.value, h.value

    def draw_button_box(
        self,
        x,
        y,
        w,
        h,
        label,
        active,
        active_bg=(0, 229, 255),
        active_fg=(10, 14, 22),
        idle_bg=(28, 34, 52),
        idle_border=(58, 70, 102),
        font=None,
    ):
        use_font = font or self.font_btn
        if active:
            # Outer glow border
            self.fill_rect(x - 2, y - 2, w + 4, h + 4, active_bg[0], active_bg[1], active_bg[2], 90)
            self.fill_rect(x, y, w, h, active_bg[0], active_bg[1], active_bg[2], 255)
            self.draw_rect(x, y, w, h, 255, 255, 255, 255, thickness=2)
            fg = active_fg
        else:
            self.fill_rect(x, y, w, h, idle_bg[0], idle_bg[1], idle_bg[2], 255)
            self.draw_rect(x, y, w, h, idle_border[0], idle_border[1], idle_border[2], 255, thickness=1)
            fg = (210, 220, 235)
        self.render_text(label, x + w // 2, y + h // 2, use_font, fg[0], fg[1], fg[2], align="center_both")

    def draw_face_circle(self, cx, cy, radius, label, active, accent_rgb):
        if active:
            self.fill_circle(cx, cy, radius + 3, accent_rgb[0], accent_rgb[1], accent_rgb[2], 95)
            self.fill_circle(cx, cy, radius, accent_rgb[0], accent_rgb[1], accent_rgb[2], 255)
            self.draw_circle(cx, cy, radius, 255, 255, 255, 255, thickness=2)
            fg = (12, 16, 24)
        else:
            self.fill_circle(cx, cy, radius, 28, 34, 52, 255)
            self.draw_circle(cx, cy, radius, accent_rgb[0], accent_rgb[1], accent_rgb[2], 180, thickness=2)
            fg = (235, 240, 250)
        self.render_text(label, cx, cy, self.font_btn, fg[0], fg[1], fg[2], align="center_both")

    def draw_joystick_well(self, cx, cy, radius, norm_x, norm_y, clicked, title, click_name):
        # Stick active if deflected > 12% or clicked
        moved = (abs(norm_x) > 0.12) or (abs(norm_y) > 0.12)
        active = moved or clicked

        # Title above stick
        title_col = (0, 229, 255) if active else (150, 165, 190)
        self.render_text(title, cx - 18, cy - radius - 18, self.font_label, title_col[0], title_col[1], title_col[2], align="center")

        # L3 / R3 click pill indicator next to title
        self.draw_button_box(
            cx + 28,
            cy - radius - 27,
            34,
            18,
            click_name,
            clicked,
            active_bg=(0, 230, 118),
            active_fg=(10, 14, 22),
            font=self.font_small,
        )

        # Outer well background & border
        self.fill_circle(cx, cy, radius, 16, 20, 32, 255)
        ring_col = (0, 230, 118) if clicked else ((0, 229, 255) if moved else (55, 68, 98))
        self.draw_circle(cx, cy, radius, ring_col[0], ring_col[1], ring_col[2], 255, thickness=2)

        # Crosshairs
        self.draw_line(cx - radius + 6, cy, cx + radius - 6, cy, 38, 46, 70)
        self.draw_line(cx, cy - radius + 6, cx, cy + radius - 6, 38, 46, 70)

        # Moving thumbstick puck
        max_travel = radius - 18
        px = int(cx + norm_x * max_travel)
        py = int(cy + norm_y * max_travel)

        # Vector line from center to puck
        if moved:
            self.draw_line(cx, cy, px, py, 0, 229, 255)

        if clicked:
            puck_fill = (0, 230, 118)
            puck_border = (255, 255, 255)
        elif moved:
            puck_fill = (0, 229, 255)
            puck_border = (255, 255, 255)
        else:
            puck_fill = (44, 54, 82)
            puck_border = (110, 128, 165)

        self.fill_circle(px, py, 16, puck_fill[0], puck_fill[1], puck_fill[2], 255)
        self.draw_circle(px, py, 16, puck_border[0], puck_border[1], puck_border[2], 255, thickness=2)

        # Coordinates readout under well
        coord_str = f"X:{norm_x:+.2f}  Y:{norm_y:+.2f}"
        c_col = (0, 229, 255) if active else (130, 145, 170)
        self.render_text(coord_str, cx, cy + radius + 12, self.font_mono, c_col[0], c_col[1], c_col[2], align="center")

    # -------------------------------------------------------------------------
    # Input Polling (SDL2 Joystick + Keyboard Fallback)
    # -------------------------------------------------------------------------
    def poll_inputs(self):
        ev = ctypes.create_string_buffer(64)
        while sdl.SDL_PollEvent(ev):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:  # SDL_QUIT
                self.running = False
            elif etype == 0x603:  # SDL_JOYBUTTONDOWN
                btn = int(ev.raw[12])
                bname = BTN_MAP.get(btn, f"BTN_{btn}")
                self.last_event_text = f"Pressed: {bname} (SDL button {btn})"
            elif etype == 0x604:  # SDL_JOYBUTTONUP
                btn = int(ev.raw[12])
                bname = BTN_MAP.get(btn, f"BTN_{btn}")
                self.last_event_text = f"Released: {bname} (SDL button {btn})"

        sdl.SDL_JoystickUpdate()

        # Re-open joystick if hotplugged
        if not self.joy and sdl.SDL_NumJoysticks() > 0:
            self.joy = sdl.SDL_JoystickOpen(0)

        if self.joy:
            # Poll all mapped buttons
            for btn_id, name in BTN_MAP.items():
                self.buttons[name] = bool(sdl.SDL_JoystickGetButton(self.joy, btn_id))

            # Poll D-Pad Hat 0
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            up = bool(hat & 0x01)
            right = bool(hat & 0x02)
            down = bool(hat & 0x04)
            left = bool(hat & 0x08)

            if up and not self.buttons["UP"]:
                self.last_event_text = "D-Pad: UP"
            if down and not self.buttons["DOWN"]:
                self.last_event_text = "D-Pad: DOWN"
            if left and not self.buttons["LEFT"]:
                self.last_event_text = "D-Pad: LEFT"
            if right and not self.buttons["RIGHT"]:
                self.last_event_text = "D-Pad: RIGHT"

            self.buttons["UP"] = up
            self.buttons["DOWN"] = down
            self.buttons["LEFT"] = left
            self.buttons["RIGHT"] = right

            # Poll Analog Axes (0=LX, 1=LY, 2=RX, 3=RY)
            num_axes = sdl.SDL_JoystickNumAxes(self.joy)
            if num_axes >= 2:
                raw_lx = sdl.SDL_JoystickGetAxis(self.joy, 0)
                raw_ly = sdl.SDL_JoystickGetAxis(self.joy, 1)
                self.lx = max(-1.0, min(1.0, raw_lx / 32767.0))
                self.ly = max(-1.0, min(1.0, raw_ly / 32767.0))
            if num_axes >= 4:
                raw_rx = sdl.SDL_JoystickGetAxis(self.joy, 2)
                raw_ry = sdl.SDL_JoystickGetAxis(self.joy, 3)
                self.rx = max(-1.0, min(1.0, raw_rx / 32767.0))
                self.ry = max(-1.0, min(1.0, raw_ry / 32767.0))

        # Check exit combo: [F + START] or [SELECT + START] held for 1.0s
        exit_combo = (self.buttons["F"] and self.buttons["START"]) or (
            self.buttons["SELECT"] and self.buttons["START"]
        )
        if exit_combo:
            if self.exit_hold_start is None:
                self.exit_hold_start = time.time()
            elif time.time() - self.exit_hold_start >= 1.0:
                self.running = False
        else:
            self.exit_hold_start = None

    # -------------------------------------------------------------------------
    # Main Frame Renderer
    # -------------------------------------------------------------------------
    def draw_frame(self):
        # 1. Background & Handheld Console Shell Outline
        self.fill_rect(0, 0, SCREEN_W, SCREEN_H, 13, 16, 25)

        # Header Bar
        self.fill_rect(0, 0, SCREEN_W, 38, 20, 25, 38)
        self.draw_line(0, 38, SCREEN_W, 38, 45, 56, 85)
        self.render_text("RG35XX H INPUT TESTER", 16, 10, self.font_title, 0, 229, 255)
        self.render_text("Hold [F + START] to Exit", SCREEN_W - 16, 12, self.font_small, 165, 180, 205, align="right")

        # Console Body Frame
        self.fill_rect(14, 48, SCREEN_W - 28, 386, 19, 23, 36)
        self.draw_rect(14, 48, SCREEN_W - 28, 386, 45, 56, 85, thickness=2)

        # ---------------------------------------------------------------------
        # 2. Top Shoulder Row: L1, L2 | VOL-, F (MENU), VOL+ | R2, R1
        # ---------------------------------------------------------------------
        sy = 58
        self.draw_button_box(28, sy, 68, 32, "L1", self.buttons["L1"], active_bg=(0, 229, 255))
        self.draw_button_box(104, sy, 68, 32, "L2", self.buttons["L2"], active_bg=(255, 171, 0))

        # Center Top: VOL-, F Button, VOL+
        self.draw_button_box(222, sy + 2, 48, 28, "VOL-", self.buttons["VOL-"], active_bg=(120, 144, 156), font=self.font_small)
        self.draw_button_box(278, sy, 84, 32, "F (MENU)", self.buttons["F"], active_bg=(255, 64, 129), active_fg=(255, 255, 255), font=self.font_label)
        self.draw_button_box(370, sy + 2, 48, 28, "VOL+", self.buttons["VOL+"], active_bg=(120, 144, 156), font=self.font_small)

        self.draw_button_box(468, sy, 68, 32, "R2", self.buttons["R2"], active_bg=(255, 171, 0))
        self.draw_button_box(544, sy, 68, 32, "R1", self.buttons["R1"], active_bg=(0, 229, 255))

        self.draw_line(24, 100, SCREEN_W - 24, 100, 35, 44, 68)

        # ---------------------------------------------------------------------
        # 3. Left Side: D-Pad Cross (UP, DOWN, LEFT, RIGHT)
        # ---------------------------------------------------------------------
        dpad_cx = 115
        dpad_cy = 185
        arm = 38
        self.render_text("D-PAD", dpad_cx, 110, self.font_label, 150, 165, 190, align="center")

        # Center hub of D-Pad
        self.fill_rect(dpad_cx - arm // 2, dpad_cy - arm // 2, arm, arm, 24, 30, 46)
        # UP
        self.draw_button_box(dpad_cx - arm // 2, dpad_cy - arm // 2 - arm, arm, arm, "U", self.buttons["UP"])
        # DOWN
        self.draw_button_box(dpad_cx - arm // 2, dpad_cy + arm // 2, arm, arm, "D", self.buttons["DOWN"])
        # LEFT
        self.draw_button_box(dpad_cx - arm // 2 - arm, dpad_cy - arm // 2, arm, arm, "L", self.buttons["LEFT"])
        # RIGHT
        self.draw_button_box(dpad_cx + arm // 2, dpad_cy - arm // 2, arm, arm, "R", self.buttons["RIGHT"])

        # ---------------------------------------------------------------------
        # 4. Center Section: SELECT (PAUSE), START & Active Input Readout
        # ---------------------------------------------------------------------
        self.render_text("SYSTEM / PAUSE", 320, 110, self.font_label, 150, 165, 190, align="center")

        self.draw_button_box(
            218,
            138,
            96,
            34,
            "SELECT / PAUSE",
            self.buttons["SELECT"],
            active_bg=(0, 230, 118),
            font=self.font_small,
        )
        self.draw_button_box(
            326,
            138,
            96,
            34,
            "START",
            self.buttons["START"],
            active_bg=(0, 230, 118),
            font=self.font_label,
        )

        # Live Pressed Summary Panel in Center
        self.fill_rect(214, 184, 212, 66, 13, 16, 25)
        self.draw_rect(214, 184, 212, 66, 42, 52, 78)
        self.render_text("ACTIVE INPUTS", 320, 191, self.font_small, 120, 138, 168, align="center")

        active_list = [k for k, v in self.buttons.items() if v]
        if abs(self.lx) > 0.15 or abs(self.ly) > 0.15:
            active_list.append("L-STICK")
        if abs(self.rx) > 0.15 or abs(self.ry) > 0.15:
            active_list.append("R-STICK")

        if active_list:
            act_str = " + ".join(active_list[:4])
            self.render_text(act_str, 320, 214, self.font_btn, 0, 230, 118, align="center")
        else:
            self.render_text("NONE (IDLE)", 320, 215, self.font_label, 90, 105, 130, align="center")

        # ---------------------------------------------------------------------
        # 5. Right Side: Face Buttons Diamond (X, Y, A, B)
        # ---------------------------------------------------------------------
        abxy_cx = 525
        abxy_cy = 185
        offset = 42
        btn_r = 21
        self.render_text("XYAB BUTTONS", abxy_cx, 110, self.font_label, 150, 165, 190, align="center")

        # North: X (Cyan/Blue)
        self.draw_face_circle(abxy_cx, abxy_cy - offset, btn_r, "X", self.buttons["X"], (41, 182, 246))
        # South: B (Amber/Yellow)
        self.draw_face_circle(abxy_cx, abxy_cy + offset, btn_r, "B", self.buttons["B"], (255, 202, 40))
        # West: Y (Emerald Green)
        self.draw_face_circle(abxy_cx - offset, abxy_cy, btn_r, "Y", self.buttons["Y"], (102, 187, 106))
        # East: A (Coral Red)
        self.draw_face_circle(abxy_cx + offset, abxy_cy, btn_r, "A", self.buttons["A"], (239, 83, 80))

        # ---------------------------------------------------------------------
        # 6. Bottom Section: Left & Right Analog Joysticks
        # ---------------------------------------------------------------------
        self.draw_joystick_well(
            200,
            345,
            52,
            self.lx,
            self.ly,
            self.buttons["L3"],
            "LEFT JOYSTICK",
            "L3",
        )
        self.draw_joystick_well(
            440,
            345,
            52,
            self.rx,
            self.ry,
            self.buttons["R3"],
            "RIGHT JOYSTICK",
            "R3",
        )

        # ---------------------------------------------------------------------
        # 7. Footer Telemetry & Exit Progress Bar
        # ---------------------------------------------------------------------
        self.fill_rect(0, 444, SCREEN_W, 36, 20, 25, 38)
        self.draw_line(0, 444, SCREEN_W, 444, 45, 56, 85)

        if self.exit_hold_start is not None:
            prog = min(1.0, (time.time() - self.exit_hold_start) / 1.0)
            bar_w = int((SCREEN_W - 32) * prog)
            self.fill_rect(16, 450, bar_w, 24, 255, 64, 129)
            self.render_text("EXITING TO MUOS...", SCREEN_W // 2, 462, self.font_label, 255, 255, 255, align="center_both")
        else:
            self.render_text(f"LAST EVENT:  {self.last_event_text}", 16, 455, self.font_mono, 180, 195, 215)

        sdl.SDL_RenderPresent(self.rend)

    def run(self):
        while self.running:
            self.poll_inputs()
            self.draw_frame()
            time.sleep(0.016)  # ~60 FPS

        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
        for f in (self.font_title, self.font_btn, self.font_label, self.font_small, self.font_mono):
            if f:
                ttf.TTF_CloseFont(f)
        ttf.TTF_Quit()
        sdl.SDL_DestroyRenderer(self.rend)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()


if __name__ == "__main__":
    app = AskalControllerApp()
    app.run()

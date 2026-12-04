"""Hardware-accelerated SDL2 + SDL2_ttf rendering primitives and reusable UI widgets."""

import os
import math
import ctypes

from .constants import SCREEN_W, SCREEN_H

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


class SdlGfx:
    """Single-responsibility SDL2 graphics context, widget library, and hotspot manager."""

    def __init__(self, title=b"AskalBot Controller"):
        sdl.SDL_Init(0x00000220)  # VIDEO | JOYSTICK
        ttf.TTF_Init()

        self.win = sdl.SDL_CreateWindow(title, 0, 0, SCREEN_W, SCREEN_H, 0)
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002)
        if not self.rend:
            self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000001)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 1)

        # Load Fonts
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

        self.font_title = ttf.TTF_OpenFont(font_sans, 15)
        self.font_btn = ttf.TTF_OpenFont(font_sans, 13)
        self.font_label = ttf.TTF_OpenFont(font_sans, 12)
        self.font_small = ttf.TTF_OpenFont(font_sans, 11)
        self.font_mono = ttf.TTF_OpenFont(font_mono, 12)

        # Virtual mouse state & registered clickable/draggable hotspots
        self.mouse_x = 320.0
        self.mouse_y = 240.0
        self.mouse_enabled = False
        self.ui_hotspots = []

    def close(self):
        for f in (self.font_title, self.font_btn, self.font_label, self.font_small, self.font_mono):
            if f:
                ttf.TTF_CloseFont(f)
        ttf.TTF_Quit()
        sdl.SDL_DestroyRenderer(self.rend)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()

    def present(self):
        sdl.SDL_RenderPresent(self.rend)

    # -------------------------------------------------------------------------
    # Hotspot & Hit-Testing
    # -------------------------------------------------------------------------
    def clear_hotspots(self):
        self.ui_hotspots.clear()

    @staticmethod
    def point_in_rect(px, py, rect):
        rx, ry, rw, rh = rect
        return (rx <= px <= rx + rw) and (ry <= py <= ry + rh)

    def register_hotspot(self, x, y, w, h, on_click=None, on_drag=None):
        self.ui_hotspots.append({
            "rect": (x, y, w, h),
            "on_click": on_click,
            "on_drag": on_drag,
        })

    def dispatch_mouse_click(self):
        for hs in reversed(self.ui_hotspots):
            if self.point_in_rect(self.mouse_x, self.mouse_y, hs["rect"]):
                if hs["on_click"]:
                    hs["on_click"]()
                    return True
                return False
        return False

    def dispatch_mouse_drag(self):
        for hs in reversed(self.ui_hotspots):
            if hs["on_drag"] and self.point_in_rect(self.mouse_x, self.mouse_y, hs["rect"]):
                hs["on_drag"](self.mouse_x, self.mouse_y)
                break

    # -------------------------------------------------------------------------
    # Low-Level Drawing Primitives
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

    def draw_thick_line(self, x1, y1, x2, y2, thickness, r, g, b, a=255):
        self.set_color(r, g, b, a)
        dx = x2 - x1
        dy = y2 - y1
        length = math.hypot(dx, dy)
        if length < 0.5:
            return
        nx = -dy / length
        ny = dx / length
        half = thickness / 2.0
        steps = max(1, int(round(thickness)))
        for i in range(steps + 1):
            off = -half + (i / float(steps)) * thickness
            ox = nx * off
            oy = ny * off
            sdl.SDL_RenderDrawLine(
                self.rend,
                int(round(x1 + ox)),
                int(round(y1 + oy)),
                int(round(x2 + ox)),
                int(round(y2 + oy)),
            )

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

    def draw_heart(self, cx, cy, size, r, g, b, a=255):
        """Renders a smooth filled heart icon centered at (cx, cy) with half-width `size`."""
        s = max(3.0, float(size))
        lobe_r = s * 0.54
        lobe_offset_x = s * 0.46
        lobe_cy = cy - s * 0.25

        self.fill_circle(cx - lobe_offset_x, lobe_cy, lobe_r, r, g, b, a)
        self.fill_circle(cx + lobe_offset_x, lobe_cy, lobe_r, r, g, b, a)

        self.set_color(r, g, b, a)
        top_y = int(lobe_cy)
        bot_y = int(cy + s * 0.95)
        span_y = max(1, bot_y - top_y)
        for y in range(top_y, bot_y + 1):
            t = (y - top_y) / float(span_y)
            half_w = int(round(s * ((1.0 - t) ** 0.82)))
            if half_w >= 0:
                rect = SDL_Rect(int(cx - half_w), int(y), int(half_w * 2 + 1), 1)
                sdl.SDL_RenderFillRect(self.rend, ctypes.byref(rect))

        if a >= 200 and s >= 5.5:
            shine_r = max(1, int(s * 0.16))
            self.fill_circle(
                int(cx - lobe_offset_x - lobe_r * 0.25),
                int(lobe_cy - lobe_r * 0.25),
                shine_r,
                255,
                205,
                220,
                220,
            )

    def render_text(self, text, x, y, font, r=255, g=255, b=255, align="left"):
        if not text or not font:
            return 0, 0
        w, h = ctypes.c_int(), ctypes.c_int()
        c_text = str(text).encode("utf-8")
        ttf.TTF_SizeUTF8(font, c_text, ctypes.byref(w), ctypes.byref(h))
        pos_x, pos_y = int(x), int(y)
        if align == "center":
            pos_x = int(x - w.value // 2)
        elif align == "right":
            pos_x = int(x - w.value)
        elif align == "left_mid":
            pos_y = int(y - h.value // 2)
        elif align == "right_mid":
            pos_x = int(x - w.value)
            pos_y = int(y - h.value // 2)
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

    # -------------------------------------------------------------------------
    # Reusable UI Widgets
    # -------------------------------------------------------------------------
    def draw_interactive_button(
        self,
        x,
        y,
        w,
        h,
        label,
        active=False,
        focused=False,
        active_bg=(0, 229, 255),
        active_fg=(10, 14, 22),
        idle_bg=(28, 35, 54),
        font=None,
        on_click=None,
    ):
        use_font = font or self.font_btn
        hovered = self.mouse_enabled and self.point_in_rect(self.mouse_x, self.mouse_y, (x, y, w, h))

        if active:
            self.fill_rect(x, y, w, h, active_bg[0], active_bg[1], active_bg[2], 255)
            fg = active_fg
        elif hovered:
            self.fill_rect(
                x, y, w, h,
                min(255, idle_bg[0] + 22),
                min(255, idle_bg[1] + 28),
                min(255, idle_bg[2] + 38),
                255,
            )
            fg = (255, 255, 255)
        else:
            self.fill_rect(x, y, w, h, idle_bg[0], idle_bg[1], idle_bg[2], 255)
            fg = (210, 222, 240)

        if focused or hovered:
            self.draw_rect(x - 1, y - 1, w + 2, h + 2, 255, 214, 0, 255, thickness=2)
        else:
            border_col = (255, 255, 255) if active else (58, 72, 106)
            self.draw_rect(x, y, w, h, border_col[0], border_col[1], border_col[2], 255, thickness=1)

        self.render_text(label, x + w // 2, y + h // 2, use_font, fg[0], fg[1], fg[2], align="center_both")
        if on_click is not None:
            self.register_hotspot(x, y, w, h, on_click=on_click)

    def draw_slider_row(
        self,
        x,
        y,
        w,
        h,
        title,
        val,
        min_v,
        max_v,
        unit,
        fmt="{:.1f}",
        focused=False,
        accent=(0, 229, 255),
        on_change=None,
    ):
        hovered = self.mouse_enabled and self.point_in_rect(self.mouse_x, self.mouse_y, (x, y, w, h))
        bg = (24, 30, 46) if not (focused or hovered) else (30, 38, 58)
        self.fill_rect(x, y, w, h, bg[0], bg[1], bg[2])
        if focused:
            self.draw_rect(x, y, w, h, 255, 214, 0, 255, thickness=2)
        else:
            self.draw_rect(x, y, w, h, 48, 60, 90, 255, thickness=1)

        self.render_text(title, x + 12, y + h // 2, self.font_label, 220, 230, 245, align="left_mid")
        val_str = f"{fmt.format(val)} {unit}".strip()
        self.render_text(val_str, x + w - 12, y + h // 2, self.font_mono, accent[0], accent[1], accent[2], align="right_mid")

        tx = x + 220
        tw = w - 340
        ty = y + h // 2 - 5
        th = 10

        self.fill_rect(tx, ty, tw, th, 12, 15, 24)
        self.draw_rect(tx, ty, tw, th, 60, 74, 108)

        ratio = max(0.0, min(1.0, (val - min_v) / max(1e-6, (max_v - min_v))))
        fill_w = int(tw * ratio)
        if fill_w > 0:
            self.fill_rect(tx, ty, fill_w, th, accent[0], accent[1], accent[2])

        kx = int(tx + fill_w)
        ky = y + h // 2
        self.fill_circle(kx, ky, 8, 255, 255, 255)
        self.draw_circle(kx, ky, 8, accent[0], accent[1], accent[2], thickness=2)

        if on_change is not None:
            def handle_drag(mx, my):
                r = max(0.0, min(1.0, (mx - tx) / float(max(1, tw))))
                on_change(min_v + r * (max_v - min_v))

            self.register_hotspot(
                tx - 10, y + 2, tw + 20, h - 4,
                on_click=lambda: handle_drag(self.mouse_x, self.mouse_y),
                on_drag=handle_drag,
            )

    def draw_compact_slider(
        self, x, y, w, h, label, val, min_v, max_v, fmt, focused, accent, on_change,
        label_w=46, val_w=56,
    ):
        cy = y + h // 2
        self.render_text(label, x, cy, self.font_small, 175, 190, 215, align="left_mid")
        tx = x + label_w + 10
        tw = max(40, w - (label_w + 10) - (val_w + 8))
        ty = cy - 4
        th = 8

        self.fill_rect(tx, ty, tw, th, 11, 14, 22)
        border = (255, 214, 0) if focused else (58, 72, 104)
        self.draw_rect(tx, ty, tw, th, border[0], border[1], border[2])

        ratio = max(0.0, min(1.0, (val - min_v) / max(1e-6, (max_v - min_v))))
        fill_w = int(tw * ratio)
        if fill_w > 0:
            self.fill_rect(tx, ty, fill_w, th, accent[0], accent[1], accent[2])

        kx = int(tx + fill_w)
        self.fill_circle(kx, cy, 6, 255, 255, 255)
        self.draw_circle(kx, cy, 6, accent[0], accent[1], accent[2], thickness=2)

        self.render_text(fmt.format(val), x + w, cy, self.font_mono, accent[0], accent[1], accent[2], align="right_mid")

        def handle_drag(mx, my):
            r = max(0.0, min(1.0, (mx - tx) / float(max(1, tw))))
            on_change(min_v + r * (max_v - min_v))

        self.register_hotspot(
            tx - 8, y, tw + 16, h,
            on_click=lambda: handle_drag(self.mouse_x, self.mouse_y),
            on_drag=handle_drag,
        )

    def draw_radar_gauge(self, cx, cy, radius, nx, ny, accent):
        moved = (abs(nx) > 0.05) or (abs(ny) > 0.05)
        self.fill_circle(cx, cy, radius, 12, 15, 24)
        border = accent if moved else (55, 68, 98)
        self.draw_circle(cx, cy, radius, border[0], border[1], border[2], thickness=2)
        self.draw_line(cx - radius + 6, cy, cx + radius - 6, cy, 34, 42, 64)
        self.draw_line(cx, cy - radius + 6, cx, cy + radius - 6, 34, 42, 64)

        max_t = radius - 14
        px = int(cx + nx * max_t)
        py = int(cy + ny * max_t)
        if moved:
            self.draw_line(cx, cy, px, py, accent[0], accent[1], accent[2])
        p_col = accent if moved else (46, 58, 88)
        self.fill_circle(px, py, 12, p_col[0], p_col[1], p_col[2])
        self.draw_circle(px, py, 12, 255, 255, 255, thickness=2)

    def draw_samsung_battery(self, x, y, percent, charging=False):
        """Draws a Samsung One UI-style rounded pill battery icon with high-contrast percentage inside."""
        pct = max(0, min(100, int(percent)))
        bw, bh = 38, 18

        # Semantic fill color tuned so white outlined digits stay 100% legible at 0..100% (including 50% split!)
        if charging:
            fill_col = (0, 178, 92)       # Charging emerald green
        elif pct <= 15:
            fill_col = (220, 48, 48)      # Critical red
        elif pct <= 30:
            fill_col = (210, 130, 0)      # Low amber
        else:
            fill_col = (72, 132, 196)     # Clean One UI slate-blue fill (crisp contrast under white digits)

        # Outer pill capsule (rounded corners via inset top/bottom & side bars)
        bg = (26, 33, 52)
        self.fill_rect(x + 2, y, bw - 4, bh, bg[0], bg[1], bg[2])
        self.fill_rect(x, y + 2, bw, bh - 4, bg[0], bg[1], bg[2])
        self.fill_rect(x + 1, y + 1, bw - 2, bh - 2, bg[0], bg[1], bg[2])

        # Proportional inner charge bar (inset 2px inside capsule)
        inner_x, inner_y = x + 2, y + 2
        inner_w, inner_h = bw - 4, bh - 4
        fill_w = int(round(inner_w * (pct / 100.0)))
        if fill_w > 0:
            self.fill_rect(inner_x, inner_y, fill_w, inner_h, fill_col[0], fill_col[1], fill_col[2])

        # Clean pill outline border + right-side terminal nub
        border = (0, 230, 118) if charging else (150, 172, 204)
        self.draw_line(x + 2, y, x + bw - 3, y, border[0], border[1], border[2])
        self.draw_line(x + 2, y + bh - 1, x + bw - 3, y + bh - 1, border[0], border[1], border[2])
        self.draw_line(x, y + 2, x, y + bh - 3, border[0], border[1], border[2])
        self.draw_line(x + bw - 1, y + 2, x + bw - 1, y + bh - 3, border[0], border[1], border[2])
        for px, py in ((x + 1, y + 1), (x + bw - 2, y + 1), (x + 1, y + bh - 2), (x + bw - 2, y + bh - 2)):
            self.fill_rect(px, py, 1, 1, border[0], border[1], border[2])

        nub_col = fill_col if pct >= 98 else border
        self.fill_rect(x + bw, y + 5, 3, bh - 10, nub_col[0], nub_col[1], nub_col[2])

        # Crisp white centered digits with 1px dark drop shadow -> readable across any % boundary!
        txt = f"{pct}"
        cx = x + bw // 2
        cy = y + bh // 2
        self.render_text(txt, cx + 1, cy + 1, self.font_small, 8, 12, 20, align="center_both")
        self.render_text(txt, cx, cy, self.font_small, 255, 255, 255, align="center_both")

        # Tiny lightning bolt badge to the left of the pill when plugged in & charging
        if charging:
            bx = x - 8
            by = y + 3
            self.draw_line(bx + 3, by, bx, by + 6, 0, 230, 118)
            self.draw_line(bx, by + 6, bx + 4, by + 6, 0, 230, 118)
            self.draw_line(bx + 4, by + 6, bx + 1, by + 12, 0, 230, 118)

    def draw_virtual_mouse(self, mouse_down):
        if not self.mouse_enabled:
            return
        mx, my = int(self.mouse_x), int(self.mouse_y)
        col = (0, 230, 118) if mouse_down else (255, 214, 0)

        self.draw_circle(mx, my, 10, col[0], col[1], col[2], thickness=2)
        self.fill_circle(mx, my, 3, 255, 255, 255)
        self.draw_line(mx - 14, my, mx - 5, my, col[0], col[1], col[2])
        self.draw_line(mx + 5, my, mx + 14, my, col[0], col[1], col[2])
        self.draw_line(mx, my - 14, mx, my - 5, col[0], col[1], col[2])
        self.draw_line(mx, my + 5, mx, my + 14, col[0], col[1], col[2])

"""Translucent HUD overlay, mini-map radar, DJI CSC progress bar, and toast banners."""

import math
import ctypes

from askal_ui.constants import SCREEN_W, SCREEN_H, CURVE_NAMES
from askal_ui.sdl_gfx import sdl, ttf, SDL_Color, SDL_Rect
from .sim_robot import MODE_DISARMED, MODE_SLEEP, MODE_WALK, MODE_TROT
from .renderer3d import CAM_NAMES


class SimHud:
    """Renders crisp non-intrusive telemetry, mini-map, and controls over the 3D scene."""

    def __init__(self, gfx, battery):
        self.gfx = gfx
        self.battery = battery
        # Texture cache for static & repeating HUD strings -> massive FPS boost on ARM!
        self._tex_cache = {}
        self._cache_rend = None

    def _draw_text(self, text, x, y, font, r=255, g=255, b=255, align="left"):
        if not text or not font:
            return 0, 0
        rend = self.gfx.rend
        if self._cache_rend != rend:
            self.clear_cache()
            self._cache_rend = rend

        key = (str(text), font, int(r), int(g), int(b))
        entry = self._tex_cache.get(key)
        if entry is None:
            if len(self._tex_cache) > 160:
                self.clear_cache()
            c_text = key[0].encode("utf-8")
            col = SDL_Color(key[2], key[3], key[4], 255)
            surf = ttf.TTF_RenderUTF8_Blended(font, c_text, col)
            if not surf:
                return 0, 0
            w, h = ctypes.c_int(), ctypes.c_int()
            ttf.TTF_SizeUTF8(font, c_text, ctypes.byref(w), ctypes.byref(h))
            tex = sdl.SDL_CreateTextureFromSurface(rend, surf)
            sdl.SDL_FreeSurface(surf)
            if not tex:
                return 0, 0
            entry = (tex, w.value, h.value)
            self._tex_cache[key] = entry

        tex, tw, th = entry
        pos_x, pos_y = int(x), int(y)
        if align == "center":
            pos_x = int(x - tw // 2)
        elif align == "right":
            pos_x = int(x - tw)
        elif align == "left_mid":
            pos_y = int(y - th // 2)
        elif align == "right_mid":
            pos_x = int(x - tw)
            pos_y = int(y - th // 2)
        elif align == "center_both":
            pos_x = int(x - tw // 2)
            pos_y = int(y - th // 2)

        dst = SDL_Rect(pos_x, pos_y, tw, th)
        sdl.SDL_RenderCopy(rend, tex, None, ctypes.byref(dst))
        return tw, th

    def clear_cache(self):
        for tex, _w, _h in self._tex_cache.values():
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self._tex_cache.clear()

    def render(
        self,
        robot,
        world,
        cam,
        fps,
        strafe_mode,
        csc_progress,
        toast_text,
        toast_alpha,
    ):
        gfx = self.gfx

        # ---------------------------------------------------------------------
        # 1. Top Status Bar (y = 0..30)
        # ---------------------------------------------------------------------
        gfx.fill_rect(0, 0, SCREEN_W, 30, 10, 14, 24, 212)
        gfx.draw_line(0, 30, SCREEN_W, 30, 38, 52, 82, 230)

        # App brand
        self._draw_text("ASKAL 3D", 10, 15, gfx.font_title, 0, 229, 255, align="left_mid")

        # Robot Preset Pill (MG996R / MG90S)
        preset_name = robot.cfg["name"]
        px = 96
        gfx.fill_rect(px, 5, 66, 20, 26, 36, 58, 240)
        gfx.draw_rect(px, 5, 66, 20, 74, 96, 140, 255)
        self._draw_text(preset_name, px + 33, 15, gfx.font_small, 215, 230, 250, align="center_both")

        # Active Mode / Armed Badge
        mode_str = robot.display_mode_name
        if not robot.armed or robot.mode == MODE_DISARMED:
            mb_bg, mb_fg = (195, 38, 54), (255, 255, 255)
        elif robot.airborne:
            mb_bg, mb_fg = (255, 214, 0), (14, 18, 28)
        elif robot.running_active:
            mb_bg, mb_fg = (255, 145, 0), (14, 18, 28)
        elif robot.mode == MODE_SLEEP:
            mb_bg, mb_fg = (118, 92, 240), (255, 255, 255)
        elif robot.mode == MODE_WALK:
            mb_bg, mb_fg = (0, 200, 105), (10, 18, 24)
        elif robot.mode == MODE_TROT:
            mb_bg, mb_fg = (0, 205, 240), (10, 18, 24)
        else:
            mb_bg, mb_fg = (42, 118, 192), (255, 255, 255)

        mx = 170
        mw = 80
        gfx.fill_rect(mx, 5, mw, 20, mb_bg[0], mb_bg[1], mb_bg[2], 245)
        self._draw_text(mode_str, mx + mw // 2, 15, gfx.font_small, mb_fg[0], mb_fg[1], mb_fg[2], align="center_both")

        # Speed readout (mm/s, quantized to 5 mm/s for cache efficiency)
        spd_q = int(round(robot.speed_mm_s / 5.0) * 5)
        spd_txt = f"{spd_q:4d} mm/s"
        self._draw_text(spd_txt, 260, 15, gfx.font_mono, 200, 222, 248, align="left_mid")

        # Camera mode pill
        cam_txt = f"CAM:{CAM_NAMES.get(cam.mode, 'CHASE')}"
        cx = 368
        gfx.fill_rect(cx, 5, 92, 20, 22, 32, 52, 235)
        gfx.draw_rect(cx, 5, 92, 20, 0, 180, 215, 255)
        self._draw_text(cam_txt, cx + 46, 15, gfx.font_small, 0, 229, 255, align="center_both")

        # FPS counter
        fps_i = int(round(fps))
        fps_col = (0, 230, 118) if fps_i >= 35 else ((255, 214, 0) if fps_i >= 22 else (255, 82, 82))
        self._draw_text(f"{fps_i:2d} FPS", 522, 15, gfx.font_mono, fps_col[0], fps_col[1], fps_col[2], align="right_mid")

        # Samsung One UI Battery Pill (top-right corner)
        if self.battery.available:
            gfx.draw_samsung_battery(SCREEN_W - 48, 6, self.battery.percent, self.battery.charging)
        else:
            gfx.draw_samsung_battery(SCREEN_W - 48, 6, 100, False)

        # ---------------------------------------------------------------------
        # 2. Top-Left Compact Telemetry Card
        # ---------------------------------------------------------------------
        tx, ty, tw, th = 10, 38, 178, 76
        gfx.fill_rect(tx, ty, tw, th, 10, 15, 26, 175)
        gfx.draw_rect(tx, ty, tw, th, 44, 60, 92, 220)

        lmode_txt = "STRAFE" if strafe_mode else "CAR-TURN"
        lmode_col = (255, 214, 0) if strafe_mode else (0, 229, 255)
        self._draw_text("L-STICK:", tx + 8, ty + 13, gfx.font_small, 145, 165, 198, align="left_mid")
        self._draw_text(lmode_txt, tx + tw - 8, ty + 13, gfx.font_small, lmode_col[0], lmode_col[1], lmode_col[2], align="right_mid")

        curve_short = CURVE_NAMES[robot.swing_curve].split(":", 1)[1].strip().split(" ")[0]
        self._draw_text("SWING:", tx + 8, ty + 30, gfx.font_small, 145, 165, 198, align="left_mid")
        self._draw_text(curve_short, tx + tw - 8, ty + 30, gfx.font_small, 196, 148, 255, align="right_mid")

        p_deg = int(round(math.degrees(robot.vis_pitch)))
        r_deg = int(round(math.degrees(robot.vis_roll)))
        self._draw_text("POSE:", tx + 8, ty + 47, gfx.font_small, 145, 165, 198, align="left_mid")
        self._draw_text(
            f"Z{int(robot.init_z)} P{p_deg:+d} R{r_deg:+d}",
            tx + tw - 8, ty + 47, gfx.font_small, 185, 228, 255, align="right_mid",
        )

        gates_col = (0, 230, 118) if world.gates_cleared >= len(world.gates) else (255, 196, 0)
        self._draw_text("GATES:", tx + 8, ty + 64, gfx.font_small, 145, 165, 198, align="left_mid")
        self._draw_text(
            f"{world.gates_cleared} / {len(world.gates)}",
            tx + tw - 8, ty + 64, gfx.font_small, gates_col[0], gates_col[1], gates_col[2], align="right_mid",
        )

        # ---------------------------------------------------------------------
        # 3. Top-Right Mini-Map Radar
        # ---------------------------------------------------------------------
        self._draw_minimap(robot, world)

        # ---------------------------------------------------------------------
        # 4. Center Toast Notification Banner (auto-sized to fit text cleanly!)
        # ---------------------------------------------------------------------
        if toast_text and toast_alpha > 0.02:
            a = int(220 * min(1.0, toast_alpha))
            tw_c, th_c = ctypes.c_int(), ctypes.c_int()
            ttf.TTF_SizeUTF8(gfx.font_btn, str(toast_text).encode("utf-8"), ctypes.byref(tw_c), ctypes.byref(th_c))
            bw = max(220, min(360, tw_c.value + 28))
            bh = 28
            bx = (SCREEN_W - bw) // 2
            by = 44
            gfx.fill_rect(bx, by, bw, bh, 14, 22, 38, a)
            gfx.draw_rect(bx, by, bw, bh, 0, 229, 255, min(255, a + 30))
            self._draw_text(toast_text, SCREEN_W // 2, by + bh // 2, gfx.font_btn, 255, 255, 255, align="center_both")

        # ---------------------------------------------------------------------
        # 5. DJI CSC Arm/Disarm Progress Banner (when both sticks held Down-In)
        # ---------------------------------------------------------------------
        if csc_progress > 0.02:
            bw, bh = 320, 44
            bx = (SCREEN_W - bw) // 2
            by = SCREEN_H - 96
            action = "DISARMING..." if robot.armed else "ARMING..."
            col = (255, 90, 90) if robot.armed else (0, 230, 118)
            gfx.fill_rect(bx, by, bw, bh, 10, 14, 24, 230)
            gfx.draw_rect(bx, by, bw, bh, col[0], col[1], col[2], 255, thickness=2)
            self._draw_text(
                f"DJI CSC: {action} ({int(csc_progress * 100)}%)",
                SCREEN_W // 2, by + 13, gfx.font_small, col[0], col[1], col[2], align="center_both",
            )
            bar_x, bar_y, bar_w, bar_h = bx + 14, by + 26, bw - 28, 10
            gfx.fill_rect(bar_x, bar_y, bar_w, bar_h, 24, 32, 50, 255)
            fill_w = int(bar_w * min(1.0, csc_progress))
            if fill_w > 0:
                gfx.fill_rect(bar_x, bar_y, fill_w, bar_h, col[0], col[1], col[2], 255)

        # ---------------------------------------------------------------------
        # 6. Disarmed Hint Pill
        # ---------------------------------------------------------------------
        if not robot.armed and csc_progress <= 0.02:
            bw, bh = 300, 26
            bx = (SCREEN_W - bw) // 2
            by = SCREEN_H - 60
            gfx.fill_rect(bx, by, bw, bh, 50, 16, 22, 215)
            gfx.draw_rect(bx, by, bw, bh, 255, 82, 82, 255)
            self._draw_text(
                "DISARMED — Hold Sticks Down-In (1.5s) to ARM",
                SCREEN_W // 2, by + bh // 2, gfx.font_small, 255, 195, 195, align="center_both",
            )

        # ---------------------------------------------------------------------
        # 7. Bottom Compact Controls Strip (y = 456..480)
        # ---------------------------------------------------------------------
        gfx.fill_rect(0, SCREEN_H - 24, SCREEN_W, 24, 10, 14, 24, 212)
        gfx.draw_line(0, SCREEN_H - 24, SCREEN_W, SCREEN_H - 24, 38, 52, 82, 230)
        self._draw_text(
            "L1:TROT L2:WALK R2:STD R1:SLP | A:RUN B:HOP Y:STRF | SEL:CAM ST:BOT R3:CRV | F+ST:QUIT",
            SCREEN_W // 2,
            SCREEN_H - 12,
            gfx.font_small,
            165,
            188,
            218,
            align="center_both",
        )

    def _draw_minimap(self, robot, world):
        gfx = self.gfx
        size = 78
        mx = SCREEN_W - size - 10
        my = 38
        cx = mx + size * 0.5
        cy = my + size * 0.5
        scale = (size * 0.45) / world.ARENA_HALF

        # Map world (+X = Up on radar, +Y = Left on radar)
        def to_map(wx, wy):
            return int(cx - wy * scale), int(cy - wx * scale)

        gfx.fill_rect(mx, my, size, size, 10, 16, 28, 185)
        gfx.draw_rect(mx, my, size, size, 48, 68, 106, 235)

        # Ramp footprint
        r = world.ramp
        rx0, ry0 = to_map(r["x3"], r["half_w"])
        rx1, ry1 = to_map(r["x0"], -r["half_w"])
        gfx.fill_rect(min(rx0, rx1), min(ry0, ry1), max(3, abs(rx1 - rx0)), max(3, abs(ry1 - ry0)), 42, 88, 138, 220)

        # Crates
        for crx, cry, hx, hy, _h, _col in world.crates:
            px, py = to_map(crx, cry)
            gfx.fill_rect(px - 2, py - 2, 4, 4, 96, 118, 158, 230)

        # Cones
        for cnx, cny, _rad, _h in world.cones:
            px, py = to_map(cnx, cny)
            gfx.fill_rect(px - 1, py - 1, 3, 3, 255, 132, 32, 240)

        # Gates
        for g in world.gates:
            gx, gy = to_map(g["x"], g["y"])
            gcol = (0, 230, 118) if g["passed"] else g["color"]
            gfx.fill_rect(gx - 3, gy - 3, 6, 6, gcol[0], gcol[1], gcol[2], 255)

        # Robot position & heading pointer
        rbx, rby = to_map(robot.world_x, robot.world_y)
        hx = int(rbx - math.sin(robot.yaw) * 7.5)
        hy = int(rby - math.cos(robot.yaw) * 7.5)
        gfx.draw_line(rbx, rby, hx, hy, 255, 255, 255, 255)
        dot_col = (255, 82, 82) if not robot.armed else ((255, 180, 0) if robot.running_active else (0, 229, 255))
        gfx.fill_rect(rbx - 2, rby - 2, 5, 5, dot_col[0], dot_col[1], dot_col[2], 255)

"""Page 2: BIND / FLEET — Multi-Robot Pairing, OLED Identify & Single/ALL Swarm Selector."""

import time

from .base import BasePage
from ..constants import SCREEN_W


class BindPage(BasePage):
    title = "2. BIND"
    legend = "[SELECT] Tabs  |  [D-Pad] Pick  |  [START] Pair/Drive  |  [Y] Blink OLED  |  [B] Unbind"

    VISIBLE_ROWS = 5

    def __init__(self):
        self.selected_idx = 0
        self.scroll_offset = 0

    def _bind_robot(self, app, robot_info, force=False):
        rid = robot_info["id"]
        rip = robot_info["ip"]
        app.show_toast(f"Pairing [{rid}] ({rip}) to fleet...")

        def on_done(ok, msg):
            if ok:
                app.sound.play_bound()
                app.show_toast(f"{msg} (Other bound bots stay paired!)")
            else:
                app.sound.play_error()
                app.show_toast(msg)

        app.robot.bind_robot_async(rid, rip, force=force, on_done=on_done)

    def _unbind_robot(self, app, robot_info):
        rid = robot_info["id"]
        rip = robot_info["ip"]

        def on_done(ok, msg):
            app.sound.play_unbound()
            app.show_toast(msg)

        app.robot.unbind_robot_async(robot_id=rid, ip=rip, on_done=on_done)

    def _select_target(self, app, target_id):
        ok, msg = app.robot.select_control_target(target_id)
        if ok:
            app.sound.play_tick(2)
        else:
            app.sound.play_error()
        app.show_toast(msg)

    def _toggle_swarm_mode(self, app):
        bots = app.robot.get_bound_robots()
        if not bots:
            app.sound.play_error()
            app.show_toast("Bind at least 1 robot first to use Swarm Sync!")
            return
        with app.robot.lock:
            is_all = (app.robot.control_target == "ALL")
        if is_all:
            self._select_target(app, bots[0]["id"])
        else:
            self._select_target(app, "ALL")

    def _identify_robot(self, app, robot_info):
        rid = robot_info["id"]
        rip = robot_info["ip"]
        app.sound.play_tick(2)
        app.show_toast(f"Blinking OLED on Robot [{rid}] ({rip})...")
        app.robot.identify_robot_async(rip)

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        fleet = app.robot.get_fleet_snapshot()
        count = len(fleet)

        if count > 0:
            self.selected_idx = max(0, min(count - 1, self.selected_idx))
        else:
            self.selected_idx = 0

        consumed = False
        if dpad_ready and dy != 0 and count > 0:
            self.selected_idx = (self.selected_idx + dy) % count
            if self.selected_idx < self.scroll_offset:
                self.scroll_offset = self.selected_idx
            elif self.selected_idx >= self.scroll_offset + self.VISIBLE_ROWS:
                self.scroll_offset = self.selected_idx - self.VISIBLE_ROWS + 1
            consumed = True

        # START: If unbound -> pair it; if already bound to us -> select as active single target!
        if app.just_pressed("START") and not app.buttons["F"] and count > 0:
            target = fleet[self.selected_idx]
            if target["boundTo"] == app.robot.controller_id:
                self._select_target(app, target["id"])
            else:
                locked_other = (target["boundTo"] not in ("", app.robot.controller_id))
                self._bind_robot(app, target, force=(locked_other and not target["armed"]))

        # Y blinks selected robot's OLED
        if app.just_pressed("Y") and count > 0:
            self._identify_robot(app, fleet[self.selected_idx])

        # B unbinds the highlighted robot (if bound to us)
        if app.just_pressed("B") and count > 0:
            target = fleet[self.selected_idx]
            if target["boundTo"] == app.robot.controller_id:
                self._unbind_robot(app, target)

        return consumed

    def render(self, app, gfx):
        fleet = app.robot.get_fleet_snapshot()
        bound_bots = app.robot.get_bound_robots()
        bound_n = len(bound_bots)

        with app.robot.lock:
            ctrl_id = app.robot.controller_id
            cur_target = app.robot.control_target

        is_swarm = (cur_target == "ALL" and bound_n > 0)

        # Top Fleet Status Banner (y=70..104)
        gfx.fill_rect(14, 70, SCREEN_W - 28, 34, 18, 22, 34)
        gfx.draw_rect(14, 70, SCREEN_W - 28, 34, 217 if is_swarm else 45, 70 if is_swarm else 58, 239 if is_swarm else 88)
        gfx.render_text(f"CTRL: {ctrl_id}  |  PAIRED: {bound_n}", 24, 87, gfx.font_mono, 0, 229, 255, align="left_mid")

        if bound_n == 0:
            gfx.render_text(
                f"UNBOUND  ({len(fleet)} nearby)",
                SCREEN_W - 24, 87, gfx.font_mono, 255, 171, 0, align="right_mid",
            )
        elif is_swarm:
            gfx.render_text(
                f"ACTIVE: SWARM ALL ({bound_n} BOTS)",
                SCREEN_W - 24, 87, gfx.font_mono, 245, 150, 255, align="right_mid",
            )
        else:
            gfx.render_text(
                f"ACTIVE: SINGLE [{cur_target}]",
                SCREEN_W - 24, 87, gfx.font_mono, 0, 230, 118, align="right_mid",
            )

        # Fleet Table Area (y=112..354)
        if not fleet:
            gfx.fill_rect(14, 112, SCREEN_W - 28, 240, 14, 18, 28)
            gfx.draw_rect(14, 112, SCREEN_W - 28, 240, 42, 54, 82)
            gfx.render_text(
                "Listening for AskalBot UDP beacons on port 4210...",
                SCREEN_W // 2, 210, gfx.font_label, 165, 180, 205, align="center_both",
            )
            gfx.render_text(
                "Power on any robots on the same Wi-Fi — bind 1 or 10+ into your fleet!",
                SCREEN_W // 2, 236, gfx.font_small, 120, 138, 168, align="center_both",
            )
        else:
            self.selected_idx = max(0, min(len(fleet) - 1, self.selected_idx))
            visible = fleet[self.scroll_offset : self.scroll_offset + self.VISIBLE_ROWS]
            for row_i, r in enumerate(visible):
                abs_idx = self.scroll_offset + row_i
                ry = 112 + row_i * 48
                is_sel = (abs_idx == self.selected_idx)
                is_mine = (r["boundTo"] == ctrl_id)
                is_other = (r["boundTo"] not in ("", ctrl_id))
                is_driving = is_mine and (cur_target == "ALL" or cur_target == r["id"])

                bg = (28, 38, 60) if is_sel else (18, 22, 34)
                gfx.fill_rect(14, ry, SCREEN_W - 28, 42, bg[0], bg[1], bg[2])
                if is_sel:
                    bcol = (255, 214, 0)
                elif is_driving and is_swarm:
                    bcol = (217, 70, 239)
                elif is_driving:
                    bcol = (0, 230, 118)
                elif is_mine:
                    bcol = (0, 170, 210)
                else:
                    bcol = (42, 54, 82)
                gfx.draw_rect(14, ry, SCREEN_W - 28, 42, bcol[0], bcol[1], bcol[2], thickness=(2 if (is_sel or is_driving) else 1))

                # Left: ID + IP (vertically balanced inside 42px row)
                gfx.render_text(f"ID: {r['id']}", 24, ry + 13, gfx.font_title, 0, 229, 255, align="left_mid")
                age_s = max(0.0, time.time() - r["last_seen"])
                gfx.render_text(f"{r['ip']} ({age_s:.0f}s)", 24, ry + 30, gfx.font_small, 150, 168, 198, align="left_mid")

                # Middle: Mode & Ownership (vertically balanced inside 42px row)
                arm_col = (0, 230, 118) if r["armed"] else (255, 171, 0)
                arm_txt = f"{r['mode']}" if r["armed"] else "DISARMED"
                gfx.render_text(arm_txt, 192, ry + 13, gfx.font_mono, arm_col[0], arm_col[1], arm_col[2], align="left_mid")

                if is_driving and is_swarm:
                    own_txt, own_col = "PAIRED | IN SWARM", (245, 150, 255)
                elif is_driving:
                    own_txt, own_col = "PAIRED | DRIVING", (0, 230, 118)
                elif is_mine:
                    own_txt, own_col = "PAIRED | STANDBY", (0, 229, 255)
                elif is_other:
                    own_txt, own_col = f"LOCKED: {r['boundTo']}", (255, 82, 82)
                else:
                    own_txt, own_col = "FREE / UNBOUND", (148, 163, 184)
                gfx.render_text(own_txt, 192, ry + 30, gfx.font_small, own_col[0], own_col[1], own_col[2], align="left_mid")

                # Right Inline Action Buttons: [BLINK] + [DRIVE/PAIR] + [UNBIND]
                gfx.draw_interactive_button(
                    372, ry + 7, 64, 28, "BLINK",
                    active=False, idle_bg=(36, 46, 72), font=gfx.font_small,
                    on_click=lambda info=r: self._identify_robot(app, info),
                )

                if is_mine:
                    drv_lbl = "ACTIVE" if (cur_target == r["id"]) else "DRIVE"
                    drv_act = (cur_target == r["id"])
                    gfx.draw_interactive_button(
                        442, ry + 7, 86, 28, drv_lbl,
                        active=drv_act, active_bg=(0, 230, 118), idle_bg=(24, 52, 68), font=gfx.font_small,
                        on_click=lambda info=r: self._select_target(app, info["id"]),
                    )
                    gfx.draw_interactive_button(
                        534, ry + 7, 84, 28, "UNBIND",
                        active=False, active_bg=(255, 82, 82), idle_bg=(68, 24, 30), font=gfx.font_small,
                        on_click=lambda info=r: self._unbind_robot(app, info),
                    )
                elif is_other and not r["armed"]:
                    gfx.draw_interactive_button(
                        442, ry + 7, 176, 28, "TAKEOVER & PAIR",
                        active=False, active_bg=(255, 171, 0), idle_bg=(68, 42, 20), font=gfx.font_small,
                        on_click=lambda info=r: self._bind_robot(app, info, force=True),
                    )
                elif is_other:
                    gfx.draw_interactive_button(
                        442, ry + 7, 176, 28, "LOCKED (ARMED)",
                        active=False, idle_bg=(48, 22, 28), font=gfx.font_small,
                        on_click=lambda: (app.sound.play_error(), app.show_toast("Cannot take over an ARMED robot!")),
                    )
                else:
                    gfx.draw_interactive_button(
                        442, ry + 7, 176, 28, "PAIR TO FLEET",
                        active=True, active_bg=(0, 229, 255), font=gfx.font_small,
                        on_click=lambda info=r: self._bind_robot(app, info, force=False),
                    )

        # Bottom Action Row (y=362..398)
        swarm_lbl = f"SWARM SYNC: ON (ALL {bound_n})" if is_swarm else f"CONTROL ALL BOUND ({bound_n})"
        gfx.draw_interactive_button(
            14, 362, 244, 36, swarm_lbl,
            active=is_swarm, active_bg=(217, 70, 239), active_fg=(255, 255, 255),
            idle_bg=(44, 26, 58), font=gfx.font_label,
            on_click=lambda: self._toggle_swarm_mode(app),
        )
        gfx.draw_interactive_button(
            266, 362, 178, 36, "SCAN FLEET (UDP)",
            active=False, active_bg=(0, 229, 255), font=gfx.font_label,
            on_click=lambda: (app.robot.send_discovery_probe(), app.sound.play_tick(1), app.show_toast("Sent UDP Fleet Discovery Probe...")),
        )
        gfx.draw_interactive_button(
            452, 362, 174, 36, "NEXT BOUND BOT",
            active=False, active_bg=(0, 230, 118), font=gfx.font_label,
            on_click=lambda: self._cycle_next(app),
        )

    def _cycle_next(self, app):
        ok, msg = app.robot.cycle_control_target(direction=1)
        if ok:
            app.sound.play_tick(2)
        else:
            app.sound.play_error()
        app.show_toast(msg)

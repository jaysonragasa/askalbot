#!/bin/sh
# HELP: Gamepad & Joystick Input Tester
# ICON: rgbcontroller
# GRID: Input Tester

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go

GOV_GO="/tmp/gov_go"
echo performance >"$(GET_VAR "device" "cpu/governor")"

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

python3 /mnt/mmc/input_tester.py >/mnt/mmc/input_tester.log 2>&1

unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED

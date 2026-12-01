#!/bin/sh
# HELP: AskalBot 3DOF Robot Dog Controller
# ICON: retroarch
# GRID: AskalBot

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go

GOV_GO="/tmp/gov_go"
echo performance >"$(GET_VAR "device" "cpu/governor")"

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

python3 /mnt/mmc/askal_bot_controller.py >/mnt/mmc/askal_bot_controller.log 2>&1

unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED

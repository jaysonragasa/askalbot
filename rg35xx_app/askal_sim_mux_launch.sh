#!/bin/sh
# HELP: AskalBot 3D Quadruped World Simulator
# ICON: rgbcontroller
# GRID: AskalBot 3D Sim

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go

GOV_GO="/tmp/gov_go"
echo performance >"$(GET_VAR "device" "cpu/governor")"

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

python3 /mnt/mmc/askal_sim_app.py >/mnt/mmc/askal_sim_app.log 2>&1

unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED

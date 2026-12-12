@echo off
setlocal enabledelayedexpansion

:: Define the absolute path to your PlatformIO executable
set "PIO_PATH=C:\Users\aragasa\.platformio\penv\Scripts\pio.exe"

:: Initialize variables to track flags
set "DO_CLEAN=0"
set "DO_ERASE=0"
set "DO_UPLOAD=0"
set "DO_OTA=0"
set "DO_FLEET_SCAN=0"
set "DO_MONITOR=0"
set "OTA_IPS="

:: Loop through all provided arguments
:parse_args
if "%~1"=="" goto run_commands
if /I "%~1"=="c" set "DO_CLEAN=1" & goto next_arg
if /I "%~1"=="clean" set "DO_CLEAN=1" & goto next_arg
if /I "%~1"=="e" set "DO_ERASE=1" & goto next_arg
if /I "%~1"=="erase" set "DO_ERASE=1" & goto next_arg
if /I "%~1"=="u" set "DO_UPLOAD=1" & goto next_arg
if /I "%~1"=="upload" set "DO_UPLOAD=1" & goto next_arg
if /I "%~1"=="o" set "DO_OTA=1" & goto next_arg
if /I "%~1"=="ota" set "DO_OTA=1" & goto next_arg
if /I "%~1"=="all" set "DO_OTA=1" & goto next_arg
if /I "%~1"=="scan" set "DO_FLEET_SCAN=1" & goto next_arg
if /I "%~1"=="m" set "DO_MONITOR=1" & goto next_arg
if /I "%~1"=="monitor" set "DO_MONITOR=1" & goto next_arg
:: Any extra argument (e.g. 192.168.1.37 192.168.1.42) is treated as an OTA target IP
set "OTA_IPS=!OTA_IPS! %~1"
:next_arg
shift
goto parse_args

:run_commands
:: 0. Scan online AskalBot fleet if requested
if "!DO_FLEET_SCAN!"=="1" (
    python "%~dp0fleet_ota.py" --list
    goto :eof
)

:: 1. Clean goes first if requested
if "!DO_CLEAN!"=="1" (
    echo [*] Cleaning project...
    "%PIO_PATH%" run -t clean
    if !errorlevel! neq 0 goto error_exit
)

:: 2. Erase goes second if requested
if "!DO_ERASE!"=="1" (
    echo [*] Erasing flash...
    "%PIO_PATH%" run -t erase
    if !errorlevel! neq 0 goto error_exit
)

:: 3. Decide to Build OR Upload
if "!DO_OTA!"=="1" (
    echo [*] Running Fleet OTA [WiFi] (builds once, flashes all discovered or specified bots)...
    python "%~dp0fleet_ota.py" !OTA_IPS!
    if !errorlevel! neq 0 goto error_exit
    goto check_monitor
)

if "!DO_UPLOAD!"=="1" (
    echo [*] Building and Uploading firmware via USB...
    "%PIO_PATH%" run -e esp32-s3-fh4r2 -t upload
    if !errorlevel! neq 0 goto error_exit
    goto check_monitor
)

:: If neither upload nor clean/erase/monitor was requested, default to build
if "!DO_CLEAN!"=="0" if "!DO_ERASE!"=="0" if "!DO_MONITOR!"=="0" (
    echo [*] Building project only...
    "%PIO_PATH%" run -e esp32-s3-fh4r2
    if !errorlevel! neq 0 goto error_exit
)

:check_monitor
:: 4. Monitor goes last if requested
if "!DO_MONITOR!"=="1" (
    echo [*] Starting Serial Monitor...
    "%PIO_PATH%" device monitor
    if !errorlevel! neq 0 goto error_exit
)

goto :eof

:error_exit
echo [!] Operation failed with error code !errorlevel!.
exit /b !errorlevel!

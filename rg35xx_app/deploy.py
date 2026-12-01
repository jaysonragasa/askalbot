import socket
import paramiko

CANDIDATE_HOSTS = ["192.168.1.57", "192.168.137.17", "192.168.137.238"]
USER = "root"
PASS = "root"

INPUT_TESTER_DIR = "/mnt/mmc/MUOS/application/Input Tester"
ASKAL_CTRL_DIR = "/mnt/mmc/MUOS/application/AskalBot Controller"


def pick_host():
    for h in CANDIDATE_HOSTS:
        s = socket.socket()
        s.settimeout(1.5)
        try:
            s.connect((h, 22))
            print(f"[*] Found RG35XX H SSH at {h}:22")
            return h
        except Exception:
            pass
        finally:
            s.close()
    raise RuntimeError(f"Could not reach RG35XX H SSH on any of: {CANDIDATE_HOSTS}")


def main():
    host = pick_host()
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(host, username=USER, password=PASS, timeout=10)

    ssh.exec_command(f'mkdir -p "{INPUT_TESTER_DIR}" "{ASKAL_CTRL_DIR}"')[1].read()
    ssh.exec_command('killall -9 python3 2>/dev/null || true')[1].read()

    sftp = ssh.open_sftp()

    # 1. Input Tester files
    with open(r"c:\Vibe\Robotics\Askal\rg35xx_app\askal_controller.py", "rb") as f:
        tester_py = f.read().replace(b"\r\n", b"\n")
    with open(r"c:\Vibe\Robotics\Askal\rg35xx_app\mux_launch.sh", "rb") as f:
        tester_sh = f.read().replace(b"\r\n", b"\n")

    for p in ["/mnt/mmc/input_tester.py", f"{INPUT_TESTER_DIR}/input_tester.py"]:
        with sftp.open(p, "wb") as rf:
            rf.write(tester_py)
    with sftp.open(f"{INPUT_TESTER_DIR}/mux_launch.sh", "wb") as rf:
        rf.write(tester_sh)

    # 2. AskalBot Controller files
    with open(r"c:\Vibe\Robotics\Askal\rg35xx_app\askal_bot_controller.py", "rb") as f:
        ctrl_py = f.read().replace(b"\r\n", b"\n")
    with open(r"c:\Vibe\Robotics\Askal\rg35xx_app\askal_mux_launch.sh", "rb") as f:
        ctrl_sh = f.read().replace(b"\r\n", b"\n")

    for p in ["/mnt/mmc/askal_bot_controller.py", f"{ASKAL_CTRL_DIR}/askal_bot_controller.py"]:
        with sftp.open(p, "wb") as rf:
            rf.write(ctrl_py)
    with sftp.open(f"{ASKAL_CTRL_DIR}/mux_launch.sh", "wb") as rf:
        rf.write(ctrl_sh)

    sftp.close()

    cmd = (
        f'chmod +x /mnt/mmc/input_tester.py "{INPUT_TESTER_DIR}/mux_launch.sh" "{INPUT_TESTER_DIR}/input_tester.py" '
        f'/mnt/mmc/askal_bot_controller.py "{ASKAL_CTRL_DIR}/mux_launch.sh" "{ASKAL_CTRL_DIR}/askal_bot_controller.py" && '
        f'python3 -m py_compile /mnt/mmc/input_tester.py /mnt/mmc/askal_bot_controller.py && '
        f'. /opt/muos/script/var/func.sh && '
        f'FRONTEND stop && echo "{ASKAL_CTRL_DIR}" >/tmp/app_go && FRONTEND start app && '
        f'sleep 2 && ps | grep -E "python|mux"'
    )
    stdin, stdout, stderr = ssh.exec_command(cmd)
    print("STDOUT:\n" + stdout.read().decode("utf-8", errors="replace"))
    err = stderr.read().decode("utf-8", errors="replace")
    if err:
        print("STDERR:\n" + err)

    ssh.close()


if __name__ == "__main__":
    main()

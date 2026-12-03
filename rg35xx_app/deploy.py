import os
import socket
import paramiko

CANDIDATE_HOSTS = ["192.168.1.57", "192.168.137.17", "192.168.137.238"]
USER = "root"
PASS = "root"

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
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


def upload_text_lf(sftp, local_path, remote_path):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)


def upload_package_dir(ssh, sftp, local_pkg_dir, remote_base_dirs):
    """Recursively upload all .py files in a local package directory to multiple remote targets."""
    uploaded_remote_files = []
    pkg_name = os.path.basename(local_pkg_dir)

    for root, _dirs, files in os.walk(local_pkg_dir):
        if "__pycache__" in root:
            continue
        rel = os.path.relpath(root, local_pkg_dir)
        rel_posix = "" if rel == "." else rel.replace("\\", "/")

        for base in remote_base_dirs:
            remote_dir = f"{base}/{pkg_name}" if not rel_posix else f"{base}/{pkg_name}/{rel_posix}"
            ssh.exec_command(f'mkdir -p "{remote_dir}"')[1].read()
            for fname in files:
                if not fname.endswith(".py"):
                    continue
                local_f = os.path.join(root, fname)
                remote_f = f"{remote_dir}/{fname}"
                upload_text_lf(sftp, local_f, remote_f)
                uploaded_remote_files.append(remote_f)

    return uploaded_remote_files


def main():
    host = pick_host()
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(host, username=USER, password=PASS, timeout=10)

    ssh.exec_command(f'mkdir -p "{INPUT_TESTER_DIR}" "{ASKAL_CTRL_DIR}"')[1].read()
    ssh.exec_command("killall -9 python3 2>/dev/null || true")[1].read()

    sftp = ssh.open_sftp()

    # 1. Input Tester files
    for p in ["/mnt/mmc/input_tester.py", f"{INPUT_TESTER_DIR}/input_tester.py"]:
        upload_text_lf(sftp, os.path.join(LOCAL_DIR, "askal_controller.py"), p)
    upload_text_lf(sftp, os.path.join(LOCAL_DIR, "mux_launch.sh"), f"{INPUT_TESTER_DIR}/mux_launch.sh")

    # 2. AskalBot Controller entry point + launcher + modular askal_ui package
    for p in ["/mnt/mmc/askal_bot_controller.py", f"{ASKAL_CTRL_DIR}/askal_bot_controller.py"]:
        upload_text_lf(sftp, os.path.join(LOCAL_DIR, "askal_bot_controller.py"), p)
    upload_text_lf(sftp, os.path.join(LOCAL_DIR, "askal_mux_launch.sh"), f"{ASKAL_CTRL_DIR}/mux_launch.sh")

    pkg_files = upload_package_dir(
        ssh,
        sftp,
        os.path.join(LOCAL_DIR, "askal_ui"),
        ["/mnt/mmc", ASKAL_CTRL_DIR],
    )
    print(f"[*] Uploaded {len(pkg_files)} modular package files to RG35XX H")

    sftp.close()

    py_check_list = " ".join(f'"{f}"' for f in pkg_files if f.startswith("/mnt/mmc/askal_ui"))
    cmd = (
        f'chmod +x /mnt/mmc/input_tester.py "{INPUT_TESTER_DIR}/mux_launch.sh" "{INPUT_TESTER_DIR}/input_tester.py" '
        f'/mnt/mmc/askal_bot_controller.py "{ASKAL_CTRL_DIR}/mux_launch.sh" "{ASKAL_CTRL_DIR}/askal_bot_controller.py" && '
        f'python3 -m py_compile /mnt/mmc/input_tester.py /mnt/mmc/askal_bot_controller.py {py_check_list} && '
        f'. /opt/muos/script/var/func.sh && '
        f'FRONTEND stop && echo "{ASKAL_CTRL_DIR}" >/tmp/app_go && FRONTEND start app && '
        f'sleep 2 && ps | grep -E "python|mux" && '
        f'echo "--- LOG ---" && cat /mnt/mmc/askal_bot_controller.log 2>/dev/null || true'
    )
    stdin, stdout, stderr = ssh.exec_command(cmd)
    print("STDOUT:\n" + stdout.read().decode("utf-8", errors="replace"))
    err = stderr.read().decode("utf-8", errors="replace")
    if err:
        print("STDERR:\n" + err)

    ssh.close()


if __name__ == "__main__":
    main()

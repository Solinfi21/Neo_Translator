"""Silent background launcher for the Neo Translator FastAPI server."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from stop_background import stop_running_server

HOST = "127.0.0.1"
PORT = 8000
APP_URL = f"http://{HOST}:{PORT}"


def _is_port_open(host: str = HOST, port: int = PORT) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    try:
        return sock.connect_ex((host, port)) == 0
    finally:
        sock.close()


def _is_status_ready() -> bool:
    try:
        with urllib.request.urlopen(f"{APP_URL}/api/status", timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def main() -> int:
    clean_marker = ROOT_DIR / "models" / "piper" / ".zero_preinstall_done"

    # Restart an older foreground server once so pre-installed packs purge and quiet mode activates.
    if _is_port_open() and not clean_marker.exists():
        stop_running_server()
        deadline = time.monotonic() + 5.0
        while _is_port_open() and time.monotonic() < deadline:
            time.sleep(0.2)

    if _is_port_open():
        webbrowser.open(APP_URL)
        return 0

    venv_scripts = ROOT_DIR / ".venv" / "Scripts"
    python_exe = venv_scripts / "pythonw.exe"
    if not python_exe.exists():
        python_exe = venv_scripts / "python.exe"
    if not python_exe.exists():
        return 1

    logs_dir = ROOT_DIR / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / "server.log"

    env = dict(os.environ)
    env["TRANSLATOR_OPEN_BROWSER"] = "0"
    env["PYTHONUNBUFFERED"] = "1"

    creationflags = 0
    if os.name == "nt":
        creationflags = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )

    cmd = [
        str(python_exe),
        "-m",
        "uvicorn",
        "app.server:app",
        "--host",
        HOST,
        "--port",
        str(PORT),
        "--log-level",
        "warning",
        "--no-access-log",
    ]

    with log_path.open("ab") as log_file:
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT_DIR),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=log_file,
            close_fds=True,
            creationflags=creationflags,
        )

    deadline = time.monotonic() + 90.0
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return 1
        if _is_status_ready():
            break
        time.sleep(0.5)

    webbrowser.open(APP_URL)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

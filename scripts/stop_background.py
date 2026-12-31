"""Stop any running background Neo Translator FastAPI server process."""

from __future__ import annotations

import os


def stop_running_server() -> int:
    """Terminate running uvicorn app.server:app processes and return stopped count."""
    try:
        import psutil
    except ImportError:
        return 0

    current_pid = os.getpid()
    targets = []
    for proc in psutil.process_iter(["pid", "cmdline"]):
        if proc.info.get("pid") == current_pid:
            continue
        cmd = " ".join(proc.info.get("cmdline") or [])
        if "uvicorn" in cmd and "app.server:app" in cmd:
            targets.append(proc)

    for proc in targets:
        try:
            proc.terminate()
        except Exception:
            pass

    if targets:
        _, alive = psutil.wait_procs(targets, timeout=3.5)
        for proc in alive:
            try:
                proc.kill()
            except Exception:
                pass
    return len(targets)


if __name__ == "__main__":
    stop_running_server()

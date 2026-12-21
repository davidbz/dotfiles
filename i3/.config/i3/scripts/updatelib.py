"""Pending package updates: shared by updates-status (polybar) and updates-popup."""
import fcntl
import json
import os
import re
import shutil
import subprocess
import time

CACHE = os.path.expanduser("~/.cache/bar-updates.json")
LINE = re.compile(r"^(\S+) (\S+) -> (\S+)")


def load():
    """{"time": last successful check, "updates": [[name, old, new, from AUR]]}"""
    try:
        with open(CACHE) as f:
            data = json.load(f)
        return {"time": float(data["time"]), "updates": [list(u) for u in data["updates"]]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"time": 0.0, "updates": []}


def _list(cmd, none, aur):
    run = subprocess.run(cmd, text=True, capture_output=True, timeout=120)
    if run.returncode not in (0, none):
        raise OSError(run.stderr.strip() or f"{cmd[0]} failed")
    return [[*m.groups(), aur] for m in map(LINE.match, run.stdout.splitlines()) if m]


def check():
    """Look for updates and save the result; False if that failed (e.g. offline).

    checkupdates works on its own copy of the package databases, so this never
    leaves the system half-synced (a partial upgrade waiting to happen)."""
    with open(CACHE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        started = time.time()
        try:
            found = _list(["checkupdates", "--nocolor"], 2, False)
        except (OSError, subprocess.SubprocessError):
            return False
        try:
            if shutil.which("yay"):
                found += _list(["yay", "-Qua", "--color", "never"], 1, True)
        except (OSError, subprocess.SubprocessError):  # AUR down: keep what we knew
            found += [u for u in load()["updates"] if u[3]]
        with open(CACHE + ".tmp", "w") as f:
            os.fchmod(f.fileno(), 0o600)
            json.dump({"time": started, "updates": found}, f)
        os.replace(CACHE + ".tmp", CACHE)
        return True

"""Who is using the microphone: shared by mic-status (polybar) and mic-popup."""
import glob
import json
import re
import subprocess

# names that say nothing about the program; its binary is used instead
GENERIC = re.compile(r"chromium|webrtc|electron|alsa plug-in|^python|^$", re.I)


def pactl(*args):
    return subprocess.run(["pactl", *args], text=True, capture_output=True,
                          timeout=3, check=True).stdout


def microphones():
    """{index: source}, without the monitors (recordings of speaker output)."""
    return {s["index"]: s for s in json.loads(pactl("-f", "json", "list", "sources"))
            if s["properties"].get("device.class") != "monitor"
            and not s["name"].endswith(".monitor")}


def program(props):
    name = re.sub(r" input$", "", props.get("application.name", ""))
    binary = props.get("application.process.binary", "")
    if GENERIC.search(name) and binary:
        name = binary[:1].upper() + binary[1:]
    return name or props.get("node.name") or "Unknown program"


def streams(mics):
    """[(program, microphone, muted)] for programs recording through PipeWire."""
    found = []
    for s in json.loads(pactl("-f", "json", "list", "source-outputs")):
        mic = mics.get(s["source"])
        if mic and not s.get("corked"):  # corked: opened but paused
            found.append((program(s["properties"]), mic["description"], mic["mute"]))
    return list(dict.fromkeys(found))


def direct():
    """Same, for programs that opened a sound card directly, bypassing PipeWire."""
    found = []
    for path in glob.glob("/proc/asound/card*/pcm*c/sub*/status"):
        try:
            with open(path) as f:
                owner = re.search(r"owner_pid\s*:\s*(\d+)", f.read())
            if not owner:
                continue
            with open(f"/proc/{owner[1]}/status") as f:  # owner may be a thread
                pid = re.search(r"^Tgid:\s*(\d+)", f.read(), re.M)[1]
            with open(f"/proc/{pid}/comm") as f:
                name = f.read().strip()
            if name in ("pipewire", "wireplumber"):
                continue
            with open(re.sub(r"pcm.*", "id", path)) as f:
                found.append((name, f"{f.read().strip()} (direct)", False))
        except (OSError, TypeError):
            continue
    return list(dict.fromkeys(found))


def all_muted(mics):
    return bool(mics) and all(m["mute"] for m in mics.values())


def mute_all(mute):
    for index in microphones():
        pactl("set-source-mute", str(index), "1" if mute else "0")

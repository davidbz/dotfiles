"""Who is using a camera: shared by cam-status (polybar) and mic-popup."""
import glob
import json
import os
import subprocess

from miclib import program


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def _streaming(video):
    """True or False from the USB link, None if this camera can't tell.

    USB webcams reserve bandwidth (a non-zero alternate setting) only while
    they stream, so merely looking for cameras doesn't count as using one."""
    device = os.path.dirname(os.path.realpath(f"{video}/device"))
    known = None
    for i in glob.glob(f"{device}/*:*"):
        if (_read(f"{i}/bInterfaceClass"), _read(f"{i}/bInterfaceSubClass")) != ("0e", "02"):
            continue
        if int(_read(f"{i}/bAlternateSetting") or 0) > 0:
            return True
        if int(_read(f"{i}/bNumEndpoints") or 0, 16) == 0:
            known = False
    return known


def _holders(nodes):
    """Programs with one of these devices open (only my own are visible)."""
    found = []
    for fd in glob.iglob("/proc/[0-9]*/fd/*"):
        try:
            if os.readlink(fd) in nodes:
                found.append(_read(f"/proc/{fd.split('/')[2]}/comm"))
        except OSError:
            continue
    return [n for n in dict.fromkeys(found) if n]


def _portal():
    """Programs getting the camera through PipeWire."""
    try:
        dump = json.loads(subprocess.run(["pw-dump"], text=True, capture_output=True,
                                         timeout=3, check=True).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    props = [(o.get("info") or {}).get("props") or {} for o in dump]
    return [program(p) for p in props if p.get("media.class") == "Stream/Input/Video"]


def users():
    """[(program, camera)]"""
    cameras = {}
    for video in glob.glob("/sys/class/video4linux/video*"):
        cameras.setdefault(os.path.realpath(f"{video}/device"), []).append(video)
    found = []
    for videos in cameras.values():
        state = _streaming(videos[0])
        if state is False:
            continue
        names = _holders({f"/dev/{os.path.basename(v)}" for v in videos})
        helpers = {"pipewire", "wireplumber"}
        if names and set(names) <= helpers:
            names = _portal()
        names = [n for n in names if n not in helpers]
        if state and not names:
            names = ["Unknown program"]
        found += [(n[:1].upper() + n[1:], _read(f"{videos[0]}/name")) for n in names]
    return list(dict.fromkeys(found))

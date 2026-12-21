"""Calcifer: his shape and moods, and the system load that drives them.
Shared by calcifer-font (bar font), calcifer-status (polybar) and calcifer-popup."""
import glob
import os

MOODS = ("sleepy", "awake", "blazing")
FRAMES = 4                 # the last frame of "awake" is a blink
LAYERS = ("body", "inner", "white", "dark")
BASE = 0x100000            # private use code points, clear of the Nerd Fonts
HOT = 85                   # degrees C
SWAY = ((0, 0, 0), (45, -50, 30), (-20, 40, -40), (-50, -15, 45))


def colors(mood, hot):
    body, inner = {"sleepy": ("#d9622b", "#f09a45"), "awake": ("#ff7a1f", "#ffc53d"),
                   "blazing": ("#ff5a14", "#ffdd55")}[mood]
    if hot:
        body, inner = "#ff2d3d", "#ff8a3c"
    return dict(zip(LAYERS, (body, inner, "#fffaf0", "#2a1410")))


def circle(x, y, r, ry=None):
    ry = ry or r
    k, l = r * .5523, ry * .5523
    return [(x + r, y), [(x + r, y + l), (x + k, y + ry), (x, y + ry)],
            [(x - k, y + ry), (x - r, y + l), (x - r, y)],
            [(x - r, y - l), (x - k, y - ry), (x, y - ry)],
            [(x + k, y - ry), (x + r, y - l), (x + r, y)]]


def flame(tall, wide, sway):
    a, b, c = sway
    pts = [(500, 0), [(760, 0), (940, 130), (940, 330)],
           [(940, 470), (910, 560), (870 + a, 730)],
           [(820, 640), (760, 570), (705, 560)],
           [(715, 720), (640, 850), (520 + b, 1000)],
           [(420, 880), (330, 760), (310, 590)],
           [(260, 610), (200, 680), (140 + c, 790)],
           [(90, 620), (60, 470), (60, 330)],
           [(60, 130), (240, 0), (500, 0)]]
    f = lambda p: (500 + (p[0] - 500) * wide, p[1] * tall)
    return [f(p) if isinstance(p, tuple) else [f(q) for q in p] for p in pts]


def shapes(mood, frame):
    """{layer: [contours]}; a contour is a start point, then cubic curves.
    Units: 1000 x 1000, y up."""
    sway = SWAY[frame]
    tall, wide = {"sleepy": (.62, .88), "awake": (.86, .96), "blazing": (1, 1)}[mood]
    tall += (0, .02, -.02, .01)[frame] * (mood != "blazing")
    out = {"body": [flame(tall, wide, sway)],
           "inner": [flame(tall * .68, wide * .74, [-s for s in sway])],
           "white": [], "dark": []}
    if mood == "sleepy" or (mood == "awake" and frame == 3):
        y = 235 if mood == "sleepy" else 330
        out["dark"] = [circle(x, y, 105, 32) for x in (325, 675)]
        if mood == "sleepy":
            out["dark"].append(circle(500, 95, 45, 25 + 8 * (frame % 2)))
        return out
    look = (-30, 0, 30, 0)[frame]
    y = 340 if mood == "awake" else 390
    out["white"] = [circle(x, y, 140) for x in (320, 680)]
    out["dark"] = [circle(x + look, y, 68) for x in (320, 680)]
    out["dark"].append(circle(500, 120, 75, 30) if mood == "awake"
                       else circle(500, 135, 130, 85))
    return out


def codepoint(mood, frame, layer):
    return BASE + MOODS.index(mood) * 0x20 + frame * 4 + LAYERS.index(layer)


def read(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def number(path, scale=1):
    try:
        return int(read(path)) / scale
    except ValueError:
        return None


class System:
    """Load and temperatures; call sample() about once a second."""

    def __init__(self):
        self.chips = {}
        for d in glob.glob("/sys/class/hwmon/hwmon*"):
            self.chips.setdefault(read(f"{d}/name"), d)
        # the graphics card with the most memory, in case the CPU has one too
        cards = glob.glob("/sys/class/drm/card*/device/gpu_busy_percent")
        self.card = max((os.path.dirname(c) for c in cards), default="",
                        key=lambda d: number(f"{d}/mem_info_vram_total") or 0)
        self.last = self._times()
        self.cpu = 0.0

    @staticmethod
    def _times():
        t = [int(x) for x in read("/proc/stat").split("\n")[0].split()[1:9]]
        return sum(t), t[3] + t[4]

    def sample(self):
        now = self._times()
        total, idle = now[0] - self.last[0], now[1] - self.last[1]
        if total > 0:
            self.cpu = 100 * (1 - idle / total)
            self.last = now
        cpu, gpu = self.chips.get("k10temp", ""), self.chips.get("amdgpu", "")
        return {"cpu": self.cpu, "cpu_temp": number(f"{cpu}/temp1_input", 1000),
                "gpu": number(f"{self.card}/gpu_busy_percent"),
                "gpu_temp": number(f"{gpu}/temp1_input", 1000),
                "gpu_power": number(f"{gpu}/power1_average", 1e6)}


class Mood:
    """Turns samples into a mood, smoothed so he doesn't flicker between two."""

    def __init__(self):
        self.load, self.mood, self.hot = 0.0, "sleepy", False

    def update(self, s):
        self.load += .5 * (max(s["cpu"], s["gpu"] or 0) - self.load)
        up = {"sleepy": 12, "awake": 55, "blazing": 101}[self.mood]
        down = {"sleepy": -1, "awake": 7, "blazing": 42}[self.mood]
        i = MOODS.index(self.mood) + (self.load > up) - (self.load < down)
        self.mood = MOODS[i]
        temp = max(s["cpu_temp"] or 0, s["gpu_temp"] or 0)
        self.hot = temp >= HOT - (5 if self.hot else 0)
        return self

"""The drawings on the sticky notes board: elements with a hand-drawn look (the
rough.js way: seeded wobble, every line drawn twice), hit tests, arrows that hold on
to what they point at, and undo. No windows here; boardlib shows and edits these.

Elements are never changed in place: el.but(x=5) makes a changed copy. So an undo step
is just a list of the elements, and a moved copy can share its computed paths."""
import math
import random
import uuid

import cairo
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo

import picturelib

FONT = "Excalifont, Playpen Sans Hebrew, Noto Sans"
NOTE_FONT = 18
HEADER = 26             # the strip on top of a note
NOTE_PAD = (12, 8)      # text margins in a note, below the strip
NOTE_MIN = (170, 110)
PREVIEW = 100           # on a note: the picture of its own canvas, with the space below
INK = "#1b2226"
GAP = 7                 # between an arrow's tip and what it points at

BOXES = ("rect", "diamond", "ellipse")
LINES = ("line", "arrow")
TYPES = BOXES + LINES + ("pen", "text", "note", "image")
DEFAULTS = {"x": 0.0, "y": 0.0, "w": 0.0, "h": 0.0, "angle": 0.0, "seed": 1,
            "stroke": "ink", "fill": "none", "fillstyle": "hachure", "width": 2,
            "dash": "solid", "rough": 1, "round": True, "opacity": 100, "text": "",
            "size": 20, "wrap": False, "group": None, "points": (), "start": None,
            "end": None, "color": 0, "hmin": 0.0, "desk": True,
            "image": "",       # the name of the picture, see picturelib
            "inside": ()}      # inside: the elements on a note's own canvas
CHOICES = {"fillstyle": ("hachure", "cross", "solid"), "dash": ("solid", "dashed", "dotted")}
# a change to one of these needs new paths
SHAPE = {"type", "w", "h", "points", "seed", "rough", "width", "dash", "round", "fillstyle"}

# stroke on the dark board, stroke on paper, fill on the dark board, fill on paper
COLORS = {
    "ink": ("#e6e8ea", INK, "#59636b", "#cfd4d8"),
    "red": ("#ff8787", "#d02b2b", "#93403f", "#ffb8b8"),
    "orange": ("#ffb454", "#c2570c", "#8d5a1c", "#ffd08a"),
    "green": ("#74dd8b", "#23803a", "#2f7143", "#a9ecb4"),
    "blue": ("#7cb8f7", "#1864ab", "#2f6296", "#a5d8ff"),
    "violet": ("#b7a1f8", "#6741d9", "#5f4c9c", "#d0bfff"),
}


def rgb(color):
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def color_of(name, paper, fill=False):
    return rgb(COLORS[name][2 * fill + paper])


def new_id():
    return uuid.uuid4().hex[:12]


class El(dict):
    __slots__ = ("cache",)

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.cache = {}

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None

    def but(self, **kw):
        new = El(self)
        new.update(kw)
        if not kw.keys() & SHAPE:
            new.cache = self.cache
        return new

    def moved(self, dx, dy):
        return self.but(x=self["x"] + dx, y=self["y"] + dy)


def make(kind, **kw):
    return El({**DEFAULTS, "id": new_id(), "type": kind, "seed": random.randrange(1, 2**31), **kw})


def clean(data):
    """An element from a file or the clipboard. Raises ValueError, KeyError or
    TypeError if it isn't one."""
    if not isinstance(data, dict) or data["type"] not in TYPES:
        raise ValueError("not an element")
    e = {"id": str(data.get("id") or new_id()), "type": data["type"]}
    for key, default in DEFAULTS.items():
        v = data.get(key, default)
        if key == "points":
            v = tuple((float(p[0]), float(p[1])) for p in v)
        elif key == "inside":
            v = tuple(clean(d) for d in v)
        elif key in ("start", "end"):
            v = v and {"id": str(v["id"]), "at": (float(v["at"][0]), float(v["at"][1]))}
        elif key == "group":
            v = v and str(v)
        elif isinstance(default, (bool, str)):
            v = type(default)(v)
        elif isinstance(default, int):
            v = int(v)
        else:
            v = float(v)
            if not math.isfinite(v):
                raise ValueError(f"bad {key}")
        if key in CHOICES and v not in CHOICES[key]:
            v = default
        e[key] = v
    if e["stroke"] not in COLORS:
        e["stroke"] = "ink"
    if e["fill"] not in COLORS:
        e["fill"] = "none"
    if e["type"] in LINES + ("pen",) and len(e["points"]) < (1 if e["type"] == "pen" else 2):
        raise ValueError("no points")
    if e["type"] == "image" and not picturelib.is_name(e["image"]):
        raise ValueError("no picture")
    e["size"], e["width"] = max(4, min(e["size"], 400)), max(1, min(e["width"], 20))
    e["w"], e["h"] = max(0.0, e["w"]), max(0.0, e["h"])
    if e["type"] == "note":
        e["w"], e["h"] = max(e["w"], NOTE_MIN[0]), max(e["h"], NOTE_MIN[1])
        e["hmin"] = max(e["hmin"] or e["h"], NOTE_MIN[1])
    return El(e)


def dump(e):
    """For JSON: without what is default anyway, and numbers kept short."""
    def short(v):
        if isinstance(v, float):
            return round(v, 2)
        if isinstance(v, (tuple, list)):
            return [short(i) for i in v]
        return {k: short(i) for k, i in v.items()} if isinstance(v, dict) else v
    out = {k: short(v) for k, v in e.items()
           if k != "inside" and (k not in DEFAULTS or v != DEFAULTS[k])}
    if e.inside:
        out["inside"] = [dump(i) for i in e.inside]
    return out


# --- geometry -----------------------------------------------------------------

def turn(x, y, cx, cy, angle):
    if not angle:
        return x, y
    s, c = math.sin(angle), math.cos(angle)
    return cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c


def center(e):
    return e.x + e.w / 2, e.y + e.h / 2


def bounds_of(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def bounds(e):
    """Left, top, right, bottom, as it looks: turned and with the curves."""
    return bounds_of(outline(e))


def bounds_all(els):
    all_ = [bounds(e) for e in els]
    return (min(b[0] for b in all_), min(b[1] for b in all_),
            max(b[2] for b in all_), max(b[3] for b in all_))


def inside(x, y, poly):
    hit, (px, py) = False, poly[-1]
    for qx, qy in poly:
        if (qy > y) != (py > y) and x < (px - qx) * (y - qy) / (py - qy) + qx:
            hit = not hit
        px, py = qx, qy
    return hit


def distance(x, y, points):
    """From a point to a line through the points."""
    if len(points) == 1:
        return math.hypot(x - points[0][0], y - points[0][1])
    best = math.inf
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / length)) if length else 0
        best = min(best, math.hypot(x - ax - t * dx, y - ay - t * dy))
    return best


def spline(points):
    """Bezier handles for a smooth curve through the points (Catmull-Rom)."""
    n = len(points)
    for i in range(n - 1):
        p0, p1, p2, p3 = (points[max(i - 1, 0)], points[i], points[i + 1],
                          points[min(i + 2, n - 1)])
        yield (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
               p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1])


def flatten(points, curved):
    if not curved or len(points) < 3:
        return list(points)
    out = [points[0]]
    for ax, ay, bx, by, x, y in spline(points):
        px, py = out[-1]
        for k in range(1, 13):
            t = k / 12
            u = 1 - t
            out.append((u**3 * px + 3 * u * u * t * ax + 3 * u * t * t * bx + t**3 * x,
                        u**3 * py + 3 * u * u * t * ay + 3 * u * t * t * by + t**3 * y))
    return out


def corners(e):
    w, h = e.w, e.h
    if e.type == "diamond":
        return [(w / 2, 0), (w, h / 2), (w / 2, h), (0, h / 2)]
    return [(0, 0), (w, 0), (w, h), (0, h)]


def radius(e):
    if e.type == "note":
        return 8
    return min(32, min(e.w, e.h) * 0.25) if e.round and e.type in BOXES + ("image",) else 0


def trimmed(e):
    """The sides of a rectangle or diamond without the rounded corners."""
    pts, r = corners(e), radius(e)
    for i, (ax, ay) in enumerate(pts):
        bx, by = pts[(i + 1) % len(pts)]
        length = math.hypot(bx - ax, by - ay) or 1
        k = min(r / length, 0.5)
        yield (ax + (bx - ax) * k, ay + (by - ay) * k, bx - (bx - ax) * k, by - (by - ay) * k,
               bx, by)


def local_outline(e):
    if "outline" not in e.cache:
        w, h = e.w, e.h
        if e.type in LINES:
            out = flatten(e.points, e.round)
        elif e.type == "pen":
            out = list(e.points)
        elif e.type == "ellipse":
            out = [(w / 2 + w / 2 * math.cos(a), h / 2 + h / 2 * math.sin(a))
                   for a in (i * math.tau / 56 for i in range(56))]
        elif not radius(e):
            out = corners(e)
        else:
            out = []
            sides = list(trimmed(e))
            for i, (ax, ay, bx, by, cx, cy) in enumerate(sides):
                nx, ny = sides[(i + 1) % len(sides)][:2]
                out.append((ax, ay))
                for t in (0, 0.25, 0.5, 0.75):
                    u = 1 - t
                    out.append((u * u * bx + 2 * u * t * cx + t * t * nx,
                                u * u * by + 2 * u * t * cy + t * t * ny))
        e.cache["outline"] = out
    return e.cache["outline"]


def outline(e):
    """Where it is on the board: a closed shape, or the path of a line."""
    cx, cy = center(e)
    if not e.angle:
        return [(x + e.x, y + e.y) for x, y in local_outline(e)]
    return [turn(x + e.x, y + e.y, cx, cy, e.angle) for x, y in local_outline(e)]


def is_open(e):
    return e.type in LINES or e.type == "pen"


def hit(e, x, y, slack):
    if is_open(e):
        x0, y0, x1, y1 = bounds(e)
        m = slack + e.width * 2
        if not (x0 - m <= x <= x1 + m and y0 - m <= y <= y1 + m):
            return bool(e.text) and label_hit(e, x, y)
        return distance(x, y, outline(e)) <= m or (bool(e.text) and label_hit(e, x, y))
    shape = outline(e)
    if e.type in ("text", "note", "image") or e.fill != "none" or e.text:
        if inside(x, y, shape):
            return True
    return distance(x, y, shape + shape[:1]) <= slack


def label_hit(e, x, y):
    bx, by, bw, bh = label_box(e)
    return bx <= x <= bx + bw and by <= y <= by + bh


def absolute(e):
    return [(x + e.x, y + e.y) for x, y in e.points]


def with_points(e, points, **kw):
    """The line or stroke through these points of the board."""
    x0, y0, x1, y1 = bounds_of(points)
    return e.but(x=x0, y=y0, w=x1 - x0, h=y1 - y0,
                 points=tuple((x - x0, y - y0) for x, y in points), **kw)


def middle(e):
    """Halfway along a line: the place for its label."""
    path = outline(e)
    half = sum(math.dist(a, b) for a, b in zip(path, path[1:])) / 2
    for a, b in zip(path, path[1:]):
        d = math.dist(a, b)
        if d and half <= d:
            return a[0] + (b[0] - a[0]) * half / d, a[1] + (b[1] - a[1]) * half / d
        half -= d
    return path[-1]


# --- text ---------------------------------------------------------------------

_scratch = cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 1, 1))


def layout(text, size, width=None, centered=False):
    # made for the unscaled scratch context: the same line breaks at every zoom, and
    # the same places as in the text views of the desktop notes
    lay = PangoCairo.create_layout(_scratch)
    font = Pango.FontDescription()
    font.set_family(FONT)
    font.set_absolute_size(size * Pango.SCALE)
    lay.set_font_description(font)
    lay.set_wrap(Pango.WrapMode.WORD_CHAR)
    if width is not None:
        lay.set_width(int(max(width, 1) * Pango.SCALE))
    if centered:
        lay.set_alignment(Pango.Alignment.CENTER)
    lay.set_text(text, -1)
    return lay


def measure(text, size, width=None):
    w, h = layout(text, size, width).get_size()
    return w / Pango.SCALE, h / Pango.SCALE


def label_width(e):
    """Room for the text in a shape."""
    share = {"ellipse": 0.72, "diamond": 0.52}.get(e.type, 1)
    return max(20, e.w * share - 16)


def label_box(e):
    """x, y, w, h of the text of an element, not turned."""
    if e.type == "note":
        w = e.w - 2 * NOTE_PAD[0]
        return e.x + NOTE_PAD[0], e.y + HEADER + NOTE_PAD[1], w, measure(e.text, NOTE_FONT, w)[1]
    if e.type == "text":
        return e.x, e.y, e.w, e.h
    if e.type in LINES:
        w, h = measure(e.text or " ", e.size)
        x, y = middle(e)
        return x - w / 2, y - h / 2, w, h
    w = label_width(e)
    h = measure(e.text or " ", e.size, w)[1]
    x, y = center(e)
    return x - w / 2, y - h / 2, w, h


def fitted(e):
    """The element with the size its text needs."""
    if e.type == "note":
        need = HEADER + NOTE_PAD[1] + label_box(e)[3] + 18 + (PREVIEW if e.inside else 0)
        h = max(e.hmin, need)
        return e.but(h=h) if abs(h - e.h) > 0.5 else e
    if e.type == "text":
        w, h = measure(e.text or " ", e.size, e.w if e.wrap else None)
        w = e.w if e.wrap else w
        return e.but(w=w, h=h) if (w, h) != (e.w, e.h) else e
    if e.type in BOXES and e.text:
        share = {"ellipse": 0.72, "diamond": 0.52}.get(e.type, 1)
        need = (label_box(e)[3] + 12) / share
        if need > e.h:
            return e.but(y=e.y - (need - e.h) / 2, h=need)
    return e


# --- the hand-drawn look ------------------------------------------------------

def _off(rng, amount):
    return rng.uniform(-amount, amount)


def _rough_line(cr, rng, x1, y1, x2, y2, rough, move=True, second=False):
    length = math.hypot(x2 - x1, y2 - y1)
    gain = 1 if length < 200 else 0.4 if length > 500 else 1.233334 - 0.0016668 * length
    off = min(2, length / 10) * rough * gain
    bow = 2 * rough * gain / 200
    mx = _off(rng, abs(bow * (y2 - y1))) if rough else 0
    my = _off(rng, abs(bow * (x2 - x1))) if rough else 0
    if second:
        off /= 2
    split = 0.2 + rng.random() * 0.2
    if move:
        cr.move_to(x1 + _off(rng, off), y1 + _off(rng, off))
    dx, dy = x2 - x1, y2 - y1
    cr.curve_to(mx + x1 + dx * split + _off(rng, off), my + y1 + dy * split + _off(rng, off),
                mx + x1 + dx * 2 * split + _off(rng, off), my + y1 + dy * 2 * split + _off(rng, off),
                x2 + _off(rng, off), y2 + _off(rng, off))


def _rough_box(cr, rng, e, second):
    if not radius(e):
        for x1, y1, x2, y2, *_ in trimmed(e):
            _rough_line(cr, rng, x1, y1, x2, y2, e.rough, second=second)
        return
    j = e.rough * min(1.3, min(e.w, e.h) / 40) * (0.6 if second else 1)
    sides = [(ax + _off(rng, j), ay + _off(rng, j), bx + _off(rng, j), by + _off(rng, j), cx, cy)
             for ax, ay, bx, by, cx, cy in trimmed(e)]
    cr.move_to(*sides[0][:2])
    for i, (ax, ay, bx, by, cx, cy) in enumerate(sides):
        bow = e.rough * math.hypot(bx - ax, by - ay) / 150
        cr.curve_to(ax + (bx - ax) * 0.3 + _off(rng, bow), ay + (by - ay) * 0.3 + _off(rng, bow),
                    ax + (bx - ax) * 0.7 + _off(rng, bow), ay + (by - ay) * 0.7 + _off(rng, bow),
                    bx, by)
        nx, ny = sides[(i + 1) % len(sides)][:2]
        cr.curve_to(bx + (cx - bx) * 0.6, by + (cy - by) * 0.6,
                    nx + (cx - nx) * 0.6, ny + (cy - ny) * 0.6, nx, ny)


def _rough_ellipse(cr, rng, e, second):
    rx, ry = e.w / 2, e.h / 2
    n = int(max(9, min(22, (rx + ry) / 12)))
    j = e.rough * min(0.035, 2.2 / max(rx + ry, 1) * 2) * (0.7 if second else 1)
    start = rng.random() * math.tau
    # a bit more than one turn, so the ends cross like in a hand-drawn circle
    pts = []
    for i in range(n + 2 if e.rough else n + 1):
        a = start + i * math.tau / n
        k = 1 + _off(rng, j)
        pts.append((rx + rx * k * math.cos(a), ry + ry * k * math.sin(a)))
    if not e.rough:
        cr.save()
        cr.translate(rx, ry)
        cr.scale(max(rx, 0.1), max(ry, 0.1))
        cr.new_sub_path()
        cr.arc(0, 0, 1, 0, math.tau)
        cr.close_path()
        cr.restore()
        return
    cr.move_to(*pts[0])
    for c in spline(pts):
        cr.curve_to(*c)


def _rough_path(cr, rng, e, second):
    pts = e.points
    if len(pts) == 2 or not e.round:
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            _rough_line(cr, rng, x1, y1, x2, y2, e.rough, second=second)
        return
    j = 1.4 * e.rough
    moved = [(x + _off(rng, j), y + _off(rng, j)) for x, y in pts]
    cr.move_to(*moved[0])
    for c in spline(moved):
        cr.curve_to(*c)


def _head(cr, rng, e, second):
    """The two strokes of the arrow tip."""
    path = local_outline(e)
    length = sum(math.dist(a, b) for a, b in zip(path, path[1:]))
    size = min(16 + 4 * e.width, length / 2)
    (x, y), left = path[-1], size
    bx, by = path[0]
    for a, b in zip(path[::-1], path[-2::-1]):
        d = math.dist(a, b)
        if d and d >= left:
            bx, by = a[0] + (b[0] - a[0]) * left / d, a[1] + (b[1] - a[1]) * left / d
            break
        left -= d
    for angle in (-0.38, 0.38):
        px, py = turn(bx, by, x, y, angle)
        _rough_line(cr, rng, px, py, x, y, e.rough, second=second)


def _hachure(e, shape, angle, gap):
    """Lines that fill a closed shape."""
    pts = [turn(x, y, 0, 0, -angle) for x, y in shape]
    y, bottom = min(p[1] for p in pts) + gap / 2, max(p[1] for p in pts)
    while y < bottom:
        cuts = sorted((bx - ax) * (y - ay) / (by - ay) + ax
                      for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1])
                      if (ay > y) != (by > y))
        for a, b in zip(cuts[::2], cuts[1::2]):
            yield *turn(a, y, 0, 0, angle), *turn(b, y, 0, 0, angle)
        y += gap


def _pen(cr, e):
    """A stroke that is thinner where the hand was faster, as the outline to fill."""
    pts, size = e.points, e.width * 3
    if len(pts) == 1:
        cr.arc(*pts[0], size * 0.4, 0, math.tau)
        return cr.copy_path(), None
    pressure, radii = 0.35, [size * 0.3]
    for a, b in zip(pts, pts[1:]):
        speed = min(1, math.dist(a, b) / size)
        pressure = min(1, pressure + (1 - speed - pressure) * speed * 0.28)
        radii.append(size * (0.5 - 0.6 * (0.5 - pressure)))
    left, right, joints = [], [], [0, len(pts) - 1]
    for i, (x, y) in enumerate(pts):
        (ax, ay), (bx, by) = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
        dx, dy = bx - ax, by - ay
        d = math.hypot(dx, dy)
        if 0 < i < len(pts) - 1 and (x - ax) * (bx - x) + (y - ay) * (by - y) <= 0:
            joints.append(i)     # a sharp turn: a round joint covers it
        if not d:
            continue
        nx, ny = -dy / d * radii[i], dx / d * radii[i]
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))
    ring = left + right[::-1]
    if ring:
        cr.move_to(*ring[0])
        for c in spline(ring):
            cr.curve_to(*c)
        cr.close_path()
    body = cr.copy_path()
    cr.new_path()
    for i in joints:
        cr.new_sub_path()
        cr.arc(*pts[i], radii[i], 0, math.tau)
    return body, cr.copy_path()


def paths(e, part):
    """Computed once per shape: "line", "fill" (hachure) or "head"."""
    if part in e.cache:
        return e.cache[part]
    cr, rng = _scratch, random.Random(f"{e.seed}{part}")
    cr.new_path()
    if e.type == "pen":
        e.cache[part] = _pen(cr, e)
        cr.new_path()
        return e.cache[part]
    if part == "fill":
        gap = 4 + 2 * e.width
        shape = local_outline(e)
        for angle in ((-0.72, 0.85) if e.fillstyle == "cross" else (-0.72,)):
            for line in _hachure(e, shape, angle, gap):
                _rough_line(cr, rng, *line, max(e.rough, 0.4))
    else:
        draw = (_head if part == "head" else _rough_path if e.type in LINES
                else _rough_ellipse if e.type == "ellipse" else _rough_box)
        # dashes drawn twice would fill each other's gaps
        for second in ((False, True) if e.rough and e.dash == "solid" else (False,)):
            draw(cr, rng, e, second)
    e.cache[part] = cr.copy_path()
    cr.new_path()
    return e.cache[part]


def rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    for cx, cy, a in ((x + w - r, y + r, -1), (x + w - r, y + h - r, 0),
                      (x + r, y + h - r, 1), (x + r, y + r, 2)):
        cr.arc(cx, cy, r, a * math.pi / 2, (a + 1) * math.pi / 2)
    cr.close_path()


def draw_preview(cr, inside, papers, w):
    """The canvas of a note in small, in the PREVIEW space w wide."""
    x, y, w, h = NOTE_PAD[0], 0, w - 2 * NOTE_PAD[0], PREVIEW - 10
    rounded(cr, x, y, w, h, 6)
    cr.set_source_rgba(*rgb(INK), 0.07)
    cr.fill()
    x0, y0, x1, y1 = bounds_all(inside)
    k = min((w - 14) / max(x1 - x0, 1), (h - 14) / max(y1 - y0, 1), 1)
    cr.save()
    cr.translate(x + w / 2, y + h / 2)
    cr.scale(k, k)
    cr.translate(-(x0 + x1) / 2, -(y0 + y1) / 2)
    for e in inside:
        draw(cr, e, papers, True)
    cr.restore()


def _draw_note(cr, e, papers, skip_text):
    w, h = e.w, e.h
    for i in range(7):       # a soft shadow
        cr.set_source_rgba(0, 0, 0, 0.045)
        rounded(cr, -i, 3 - i * 0.6, w + 2 * i, h + 1.6 * i, 8 + i)
        cr.fill()
    rounded(cr, 0, 0, w, h, 8)
    cr.set_source_rgb(*rgb(papers[e.color % len(papers)]))
    cr.fill_preserve()
    cr.save()
    cr.clip()
    ink = rgb(INK)
    cr.rectangle(0, 0, w, HEADER)
    cr.set_source_rgba(*ink, 0.07)
    cr.fill()
    if e.text and not skip_text:
        cr.set_source_rgb(*ink)
        cr.move_to(NOTE_PAD[0], HEADER + NOTE_PAD[1])
        PangoCairo.show_layout(cr, layout(e.text, NOTE_FONT, w - 2 * NOTE_PAD[0]))
    if e.inside:
        cr.translate(0, h - PREVIEW)
        draw_preview(cr, e.inside, papers, w)
    cr.restore()


def _draw_image(cr, e, stroke):
    if not e.angle:      # on whole pixels, or it gets blurry
        x, y = cr.user_to_device(0, 0)
        cr.translate(*cr.device_to_user_distance(round(x) - x, round(y) - y))
    for x, y in local_outline(e):
        cr.line_to(x, y)
    cr.close_path()
    if not picturelib.fill(cr, e.image, e.w, e.h):
        cr.move_to(0, 0)         # the file is gone: a crossed box
        cr.line_to(e.w, e.h)
        cr.move_to(e.w, 0)
        cr.line_to(0, e.h)
        cr.set_source_rgba(*stroke, 0.5)
        cr.set_line_width(1.5)
        cr.stroke()


def draw(cr, e, papers, paper=False, skip_text=False, fade=1.0):
    """Draw an element. paper: it lies on a note, so use the darker colors."""
    alpha = e.opacity / 100 * fade
    if alpha < 1:
        cr.push_group()
    cr.save()
    cr.new_path()
    cx, cy = center(e)
    cr.translate(cx, cy)
    cr.rotate(e.angle)
    cr.translate(-e.w / 2, -e.h / 2)
    stroke = color_of(e.stroke, paper)
    if e.type == "note":
        _draw_note(cr, e, papers, skip_text)
    elif e.type == "pen":
        cr.set_source_rgb(*stroke)
        for path in paths(e, "line"):
            if path:
                cr.append_path(path)
                cr.fill()
    elif e.type == "image":
        _draw_image(cr, e, stroke)
    elif e.type != "text":
        _draw_shape(cr, e, stroke, paper, bool(e.text) or skip_text)
    if e.text and not skip_text and e.type != "note":
        x, y, w, _ = label_box(e)
        boxed = e.type in BOXES
        cr.move_to(x - e.x, y - e.y)
        cr.set_source_rgb(*stroke)
        PangoCairo.show_layout(cr, layout(
            e.text, e.size, w if boxed or e.wrap else None, e.type != "text"))
    cr.restore()
    if alpha < 1:
        cr.pop_group_to_source()
        cr.paint_with_alpha(alpha)


def _draw_shape(cr, e, stroke, paper, labelled):
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    if e.fill != "none" and e.type in BOXES:
        cr.set_source_rgb(*color_of(e.fill, paper, True))
        if e.fillstyle == "solid":
            for x, y in local_outline(e):
                cr.line_to(x, y)
            cr.close_path()
            cr.fill()
        else:
            cr.append_path(paths(e, "fill"))
            cr.set_line_width(max(1, e.width * 0.6))
            cr.stroke()
    cr.save()
    if labelled and e.type in LINES:     # leave a gap for the label
        x, y, w, h = label_box(e)
        cr.rectangle(-1e5, -1e5, 2e5, 2e5)
        cr.rectangle(x - e.x + w + 5, y - e.y, -w - 10, h)
        cr.clip()
    cr.set_source_rgb(*stroke)
    cr.set_line_width(e.width)
    if e.dash != "solid":
        cr.set_dash([8, 8 + e.width] if e.dash == "dashed" else [0.1, 5 + e.width])
        cr.set_line_width(e.width + 0.5)
    cr.append_path(paths(e, "line"))
    cr.stroke()
    if e.type == "arrow":
        cr.set_dash([])
        cr.append_path(paths(e, "head"))
        cr.stroke()
    cr.restore()


# --- arrows that hold on to things --------------------------------------------



def anchor(e, x, y):
    """Remember a point of an element, relative to its size."""
    x, y = turn(x, y, *center(e), -e.angle)
    return {"id": e.id, "at": (max(0.0, min(1.0, (x - e.x) / (e.w or 1))),
                               max(0.0, min(1.0, (y - e.y) / (e.h or 1))))}


def anchor_point(e, at):
    return turn(e.x + at[0] * e.w, e.y + at[1] * e.h, *center(e), e.angle)


def touch(e, target, origin):
    """Where a line from origin to target meets the outline of e."""
    shape = outline(e)
    (tx, ty), (ox, oy) = target, origin
    dx, dy = tx - ox, ty - oy
    length = math.hypot(dx, dy)
    if not length or inside(ox, oy, shape):
        return target
    # a bit further than the target, which may lie just on the outline
    far = 1 + 12 / length
    best = None
    for (ax, ay), (bx, by) in zip(shape, shape[1:] + shape[:1]):
        ex, ey = bx - ax, by - ay
        det = dx * ey - dy * ex
        if not det:
            continue
        t = ((ax - ox) * ey - (ay - oy) * ex) / det
        u = ((ax - ox) * dy - (ay - oy) * dx) / det
        if 0 <= t <= far and 0 <= u <= 1 and (best is None or t < best):
            best = t
    if best is None:
        return target
    t = max(0, best - GAP / length)
    return ox + dx * t, oy + dy * t


def pictures(els):
    """The names of the pictures in use, also on the canvases inside notes."""
    return {e.image for e in els if e.image}.union(*(pictures(e.inside) for e in els if e.inside))


# --- the board's content ------------------------------------------------------

class Scene:
    def __init__(self, els=()):
        self.els = {e.id: e for e in els}      # bottom to top
        self.reset()

    def reset(self):
        """Forget the undo steps."""
        self.undone, self.done, self.base = [], [], dict(self.els)

    def put(self, *els):
        for e in els:
            self.els[e.id] = e

    def remove(self, ids):
        for i in ids:
            self.els.pop(i, None)

    def commit(self):
        """Make everything since the last commit one undo step."""
        if list(self.els.values()) == list(self.base.values()):
            return False
        self.done.append(self.base)
        del self.done[:-300]
        self.undone.clear()
        self.base = dict(self.els)
        return True

    def step(self, back):
        source, target = (self.done, self.undone) if back else (self.undone, self.done)
        if not source:
            return False
        target.append(self.base)
        self.base = source.pop()
        self.els = dict(self.base)
        return True

    def at(self, x, y, slack, want=lambda e: True):
        """The topmost element there."""
        for e in reversed(self.els.values()):
            if want(e) and hit(e, x, y, slack):
                return e
        return None

    def target_at(self, x, y, slack):
        """What an arrow would attach to there: also the inside of an empty shape."""
        for e in reversed(self.els.values()):
            if not is_open(e):
                shape = outline(e)
                if inside(x, y, shape) or distance(x, y, shape + shape[:1]) <= slack:
                    return e
        return None

    def with_groups(self, ids):
        groups = {self.els[i].group for i in ids if i in self.els} - {None}
        return {i for i, e in self.els.items() if i in ids or e.group in groups}

    def riders(self, note):
        """What is drawn on a note, and so moves along with it."""
        on, out = False, []
        x0, y0, x1, y1 = note.x - 4, note.y - 4, note.x + note.w + 4, note.y + note.h + 4
        for e in self.els.values():
            if e.id == note.id:
                on = True
            elif on and e.type != "note" and not (e.start or e.end):
                b = bounds(e)
                if b[0] >= x0 and b[1] >= y0 and b[2] <= x1 and b[3] <= y1:
                    out.append(e)
        return out

    def with_riders(self, ids):
        out = set(ids)
        for i in ids:
            if self.els[i].type == "note":
                out.update(e.id for e in self.riders(self.els[i]))
        return out

    def on_paper(self):
        """The elements whose middle lies on a note."""
        notes, out = [], set()
        for e in self.els.values():
            if e.type == "note":
                notes.append((e.x, e.y, e.x + e.w, e.y + e.h))
            elif notes:
                x, y = middle(e) if e.type in LINES else center(e)
                if any(a <= x <= c and b <= y <= d for a, b, c, d in notes):
                    out.add(e.id)
        return out

    def is_blank(self, note):
        """An empty note that nothing is drawn on or points at."""
        return (not note.text.strip() and not note.inside and not self.riders(note)
                and not any(b and b["id"] == note.id
                            for e in self.els.values() for b in (e.start, e.end)))

    def relink(self):
        """Let the arrows follow what they are attached to."""
        for e in list(self.els.values()):
            if not (e.start or e.end):
                continue
            a, b = (bound and self.els.get(bound["id"]) for bound in (e.start, e.end))
            start, end = e.start if a else None, e.end if b else None
            pts = absolute(e)
            first = anchor_point(a, start["at"]) if a else pts[0]
            last = anchor_point(b, end["at"]) if b else pts[-1]
            two = len(pts) == 2
            if a:
                pts[0] = touch(a, first, last if two else pts[1])
            if b:
                pts[-1] = touch(b, last, first if two else pts[-2])
            old = absolute(e)
            if (start, end) != (e.start, e.end) or any(
                    math.dist(p, q) > 0.01 for p, q in zip(pts, old)):
                self.put(with_points(e, pts, start=start, end=end))

    def reorder(self, ids, where):
        """where: front, back, up or down."""
        order, ids = list(self.els), set(ids)
        if where in ("front", "back"):
            mine = [i for i in order if i in ids]
            rest = [i for i in order if i not in ids]
            order = rest + mine if where == "front" else mine + rest
        else:
            step = 1 if where == "up" else -1
            walk = range(len(order) - 2, -1, -1) if step == 1 else range(1, len(order))
            for k in walk:
                if order[k] in ids and order[k + step] not in ids:
                    order[k], order[k + step] = order[k + step], order[k]
        self.els = {i: self.els[i] for i in order}

    def copies(self, ids, dx=0, dy=0):
        """Copies of elements, still attached to each other and in the same groups."""
        return self.renamed([e for i, e in self.els.items() if i in ids], dx, dy)

    @staticmethod
    def renamed(els, dx=0, dy=0):
        new = {e.id: new_id() for e in els}
        groups = {e.group: new_id() for e in els if e.group}

        def link(bound):
            return {**bound, "id": new[bound["id"]]} if bound and bound["id"] in new else None
        return [e.moved(dx, dy).but(id=new[e.id], group=groups.get(e.group), desk=True,
                                    start=link(e.start), end=link(e.end)) for e in els]

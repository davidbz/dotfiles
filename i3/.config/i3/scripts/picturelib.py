"""The pictures pasted on the sticky notes board. An element only has the name of its
picture; the files are in ~/.local/share/sticky-notes/images, named after their content,
so copies share one file."""
import hashlib
import os
import re

import cairo
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib

FOLDER = os.path.join(GLib.get_user_data_dir(), "sticky-notes", "images")
NAME = re.compile(r"[0-9a-f]{32}\.[a-z0-9]{1,5}")
MAX_BYTES = 64 << 20
MAX_SIDE = 4096         # larger pictures are shown from a smaller copy
KEEP = 160 << 20        # bytes of pictures to hold in memory

_loaded = {}            # name: the picture and its halved copies, last used at the end


def is_name(name):
    return bool(NAME.fullmatch(name))


def _decode(data):
    """The picture as a pixbuf, and its file type. Raises GLib.Error."""
    loader = GdkPixbuf.PixbufLoader()

    def limit(_l, w, h):
        k = MAX_SIDE / max(w, h, 1)
        if k < 1:
            loader.set_size(max(1, round(w * k)), max(1, round(h * k)))
    loader.connect("size-prepared", limit)
    try:
        loader.write(data)
    finally:
        loader.close()
    pixbuf = loader.get_pixbuf()
    return pixbuf.apply_embedded_orientation() or pixbuf, loader.get_format().get_extensions()[0]


def add(data):
    """Store a picture. Its name, width and height, or None if it can't be read."""
    if not data or len(data) > MAX_BYTES:
        return None
    try:
        pixbuf, kind = _decode(data)
    except (GLib.Error, AttributeError, IndexError):
        return None
    name = f"{hashlib.sha256(data).hexdigest()[:32]}.{kind.lower()}"
    if not is_name(name):
        return None
    path = os.path.join(FOLDER, name)
    if not os.path.exists(path):
        os.makedirs(FOLDER, mode=0o700, exist_ok=True)
        with open(path + ".tmp", "wb", opener=lambda p, fl: os.open(p, fl, 0o600)) as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + ".tmp", path)
    _remember(name, pixbuf)
    return name, pixbuf.get_width(), pixbuf.get_height()


def add_file(path):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, "rb") as f:
            return add(f.read())
    except OSError:
        return None


def _remember(name, pixbuf):
    _loaded.pop(name, None)
    _loaded[name] = [Gdk.cairo_surface_create_from_pixbuf(pixbuf, 1, None)] if pixbuf else []
    size = 0
    for old in reversed(list(_loaded)):
        size += sum(s.get_stride() * s.get_height() for s in _loaded[old][:1])
        if size > KEEP and old != name:
            del _loaded[old]


def _sizes(name):
    if name in _loaded:
        _loaded[name] = _loaded.pop(name)
    else:
        try:
            with open(os.path.join(FOLDER, name), "rb") as f:
                _remember(name, _decode(f.read())[0])
        except (OSError, GLib.Error, AttributeError, IndexError):
            _remember(name, None)       # don't try again for every frame
    return _loaded[name]


def forget():
    """Free the memory. Pictures are read again when they are needed."""
    _loaded.clear()


def _half(surface):
    w, h = surface.get_width(), surface.get_height()
    half = cairo.ImageSurface(surface.get_format(), max(1, w // 2), max(1, h // 2))
    cr = cairo.Context(half)
    cr.scale(half.get_width() / w, half.get_height() / h)
    cr.set_source_surface(surface)
    cr.get_source().set_filter(cairo.FILTER_BILINEAR)
    cr.get_source().set_extend(cairo.EXTEND_PAD)
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.paint()
    return half


def fill(cr, name, w, h):
    """Fill the current path with the picture, w by h big at 0, 0. False if it's gone."""
    sizes = _sizes(name)
    if not sizes:
        return False
    # start from a copy that is less than twice too big: fast, and small text stays readable
    kx = max(abs(v) for v in cr.user_to_device_distance(1, 0))
    ky = max(abs(v) for v in cr.user_to_device_distance(0, 1))
    dx, dy = cr.get_target().get_device_scale()
    pw, ph, i = w * kx * dx, h * ky * dy, 0
    while min(sizes[i].get_width() / max(pw, 1), sizes[i].get_height() / max(ph, 1)) >= 2:
        i += 1
        if i == len(sizes):
            sizes.append(_half(sizes[-1]))
    surface = sizes[i]
    sw, sh = surface.get_width(), surface.get_height()
    pattern = cairo.SurfacePattern(surface)
    pattern.set_matrix(cairo.Matrix(sw / w, 0, 0, sh / h, 0, 0))
    pattern.set_extend(cairo.EXTEND_PAD)
    same = abs(pw - sw) < 0.5 and abs(ph - sh) < 0.5 and not cr.get_matrix()[1]
    pattern.set_filter(cairo.FILTER_NEAREST if same else cairo.FILTER_BILINEAR)
    cr.set_source(pattern)
    cr.fill()
    return True


def tidy(used):
    """Put the files that no element uses in the trash."""
    try:
        names = os.listdir(FOLDER)
    except OSError:
        return
    for name in names:
        if is_name(name) and name not in used:
            try:
                Gio.File.new_for_path(os.path.join(FOLDER, name)).trash()
            except GLib.Error:
                pass         # no trash there: better a file too many

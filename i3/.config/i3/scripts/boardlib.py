"""The board of the sticky notes: draw on a see-through sheet over the desktop, with
the tools and shortcuts of Excalidraw. sketchlib has the elements; sticky-notes opens
the board and turns its notes back into desktop notes when it closes."""
import json
import math
import re
import time

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

import picturelib
import sketchlib as sk
from popuplib import WAYLAND, palette

CTRL, SHIFT, ALT = (Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK,
                    Gdk.ModifierType.MOD1_MASK)
NOTE_SIZE = (240, 200)
ZOOM = (0.1, 8)
CLIP = "sticky-board"        # marks copied elements in the clipboard
PICTURES = ("image/png", "image/jpeg", "image/webp", "image/gif")   # best first

# name, key, number, icon, hint. Icons: M/L/C as in SVG, O cx cy rx ry, F fills
TOOLS = [
    ("hand", "h", "", "M6 11 L6 6 M6 9 C6 4 9 4 9 8 L9 4 M9 9 L9 4 C9 2 12 2 12 4 L12 9 M12 5 "
     "C12 3 15 3 15 5 L15 12 C15 19 7 19 5 14 L3 11 C3 9 5 9 6 11",
     "Drag to move around. Also: hold Space, the middle button, or scroll"),
    ("select", "v", "1", "M4 3 L16 9 L10.5 10.5 L8.5 16 L4 3 F",
     "Click or drag around things to select. Double-click to write"),
    ("rect", "r", "2", "M5 4 L15 4 C16.5 4 17 4.500 17 6 L17 14 C17 15.500 16.500 16 15 16 L5 16 "
     "C3.500 16 3 15.500 3 14 L3 6 C3 4.500 3.500 4 5 4", "Drag. Shift: square"),
    ("diamond", "d", "3", "M10 2.500 L17.500 10 L10 17.500 L2.500 10 L10 2.500 L12 4.500",
     "Drag. Shift: same width and height"),
    ("ellipse", "o", "4", "O10 10 7.500 6.500", "Drag. Shift: circle"),
    ("arrow", "a", "5", "M3 10 L17 10 M12 5.500 L17 10 L12 14.500",
     "Drag, or click for each point. Ends on a shape or note stay attached to it"),
    ("line", "l", "6", "M3.500 14 L16.500 6", "Drag, or click for each point. Shift: straight angles"),
    ("pen", "p", "7", "M3 17 L4 13 L13.500 3.500 C15 2 18 5 16.500 6.500 L7 16 L3 17 M12 5 L15 8",
     "Draw freely. What you draw on a note stays on it"),
    ("text", "t", "8", "M4 6 L4 4 L16 4 L16 6 M10 4 L10 16 M7.500 16 L12.500 16",
     "Click where the text should start"),
    ("note", "n", "9", "M3 3 L17 3 L17 12 L12 17 L3 17 L3 3 M17 12 L12 12 L12 17",
     "Click for a note, or drag its size. Notes stay on the desktop"),
    ("eraser", "e", "0", "M8 16.500 L3 11.500 L11 3.500 L17 9.500 L10 16.500 L8 16.500 L17 16.500 M6.500 8 L12.500 14",
     "Drag over what should go"),
    ("laser", "k", "", "M4 16 L10 10 M12 3 L12 6 M17 8 L14 8 M15.500 4.500 L13.500 6.500 M8 5 L9 6 M15 12 L14 11",
     "Point at things. The trail fades by itself"),
]
HINTS = {t[0]: t[4] for t in TOOLS}
CURSORS = {"hand": "grab", "select": "default", "text": "text", "eraser": "none"}
HANDLE_CURSORS = {"nw": "nwse-resize", "se": "nwse-resize", "ne": "nesw-resize",
                  "sw": "nesw-resize", "n": "ns-resize", "s": "ns-resize", "e": "ew-resize",
                  "w": "ew-resize", "turn": "grab"}
ICONS = {
    "undo": "M7 4 L3.500 7.500 L7 11 M3.500 7.500 L12 7.500 C18 7.500 18 15.500 12 15.500 L8 15.500",
    "redo": "M13 4 L16.500 7.500 L13 11 M16.500 7.500 L8 7.500 C2 7.500 2 15.500 8 15.500 L12 15.500",
    "lock": "M5 9 L15 9 L15 16.500 L5 16.500 L5 9 M7 9 L7 6 C7 2.500 13 2.500 13 6 L13 9",
    "close": "M5 5 L15 15 M15 5 L5 15",
    "copy": "M7 7 L16.500 7 L16.500 16.500 L7 16.500 L7 7 M4 13 L3.500 13 L3.500 3.500 L13 3.500 L13 4",
    "photo": "M3 5 L17 5 L17 15.500 L3 15.500 L3 5 M3 13 L7.500 9 L12 14 M11 13 L13.500 10.500 L17 14 M13 7.500 L13.500 7.500",
    "trash": "M4 6 L16 6 M8 6 L8 3.500 L12 3.500 L12 6 M5.500 6 L6.500 16.500 L13.500 16.500 L14.500 6",
    "glass": "O10 10 7 7 M6 13 L13 6 M8.500 15 L15 8.500",
    "back": "M4 16.500 L16 16.500 M10 3 L10 13 M6 9 L10 13 L14 9",
    "down": "M10 4 L10 15 M6 11 L10 15 L14 11", "up": "M10 16 L10 5 M6 9 L10 5 L14 9",
    "front": "M4 3.500 L16 3.500 M10 17 L10 7 M6 11 L10 7 L14 11",
    "group": "M3 3 L10 3 L10 10 L3 10 L3 3 M10 7 L17 7 L17 17 L7 17 L7 10",
    "inside": "M3 3 L17 3 L17 17 L3 17 L3 3 M6.500 13.500 L7 11 L12 6 L14 8 L9 13 L6.500 13.500",
    "left": "M12 4 L6 10 L12 16",
    "hachure": "M3 9 L9 3 M3 16 L16 3 M8 17 L17 8 M14 17 L17 14",
    "cross": "M3 10 L10 3 M4 16 L16 4 M10 17 L17 10 M3 10 L10 17 M4 4 L16 16 M10 3 L17 10",
    "solid": "M4 4 L16 4 L16 16 L4 16 L4 4 F",
    "thin": "W1.2 M3 10 L17 10", "medium": "W2.6 M3 10 L17 10", "thick": "W4.5 M3 10 L17 10",
    "line": "M2 10 L18 10", "dashed": "M2 10 L6 10 M8.500 10 L12 10 M14.500 10 L18 10",
    "dotted": "W2.2 M3 10 L3.100 10 M7.700 10 L7.800 10 M12.300 10 L12.400 10 M17 10 L17.100 10",
    "neat": "M3 13 C7 4 13 4 17 13", "artist": "M3 12 C5 5 8 6 10 10 C12 15 14 14 17 6",
    "wild": "M2.500 13 C4 1 7 5 7 11 C7 18 11 16 10.500 8 C10 2 14 3 14 10 C14 16 17 14 17.500 6",
    "sharp": "M4 16 L4 4 L16 4", "soft": "M4 16 L4 11 C4 6 6 4 11 4 L16 4",
}

CSS = """
.island {{ background-color: {bg}; border: 1px solid alpha({muted}, 0.45); border-radius: 12px;
           padding: 5px; box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35); }}
.island *, .hint {{ font-family: "JetBrainsMono Nerd Font"; font-size: 12px; color: {fg}; }}
.island button {{ background: none; border: none; box-shadow: none; text-shadow: none; outline: none;
                  padding: 5px; min-width: 0; min-height: 0; border-radius: 8px;
                  transition: background-color 120ms; }}
.island button:hover {{ background-color: alpha({primary}, 0.18); }}
.island button.on {{ background-color: alpha({primary}, 0.34); }}
.island button:disabled {{ opacity: 0.35; }}
.island .key {{ font-size: 9px; color: {muted}; }}
.island .title {{ font-size: 11px; color: {muted}; margin: 7px 3px 2px 3px; }}
.island .swatch {{ min-width: 20px; min-height: 20px; padding: 0; margin: 3px;
                   border-radius: 6px; border: 1px solid alpha({fg}, 0.25); }}
.island .swatch.on {{ box-shadow: 0 0 0 2px {bg}, 0 0 0 4px {primary}; }}
.island .none {{ background-image: linear-gradient(135deg, transparent 46%, {fg} 47%, {fg} 53%, transparent 54%); }}
.island scale trough {{ min-height: 4px; background-color: alpha({muted}, 0.5); border: none; border-radius: 9px; }}
.island scale highlight {{ background-color: {primary}; border: none; min-height: 4px; border-radius: 9px; }}
.island scale slider {{ background: {fg}; border: none; box-shadow: none; min-width: 12px; min-height: 12px;
                        margin: -5px; border-radius: 99px; }}
.hint {{ color: alpha({fg}, 0.75); padding: 2px 10px; border-radius: 9px; background-color: alpha({bg}, 0.75); }}
.help label {{ padding: 2px 8px; }}
.help .head {{ color: {primary}; font-weight: 700; padding-top: 8px; }}
.help .keys {{ color: {accent}; }}
.board-edit, .board-edit text {{ background: none; }}
"""

HELP = [
    ("Tools", [("V R D O A L", "select, rectangle, diamond, ellipse, arrow, line"),
               ("P T N E K", "pen, text, note, eraser, laser"),
               ("Q", "keep the tool after drawing"), ("Enter, double-click", "write in it"),
               ("double-click a preview", "open the canvas inside a note")]),
    ("View", [("scroll, Space+drag", "move around"), ("Ctrl+scroll", "zoom"),
              ("Ctrl+0", "back to the desktop view"), ("Shift+1", "show everything"),
              ("B", "see the screen clearly / frosted")]),
    ("Edit", [("Ctrl+Z  Ctrl+Shift+Z", "undo, redo"), ("Ctrl+C X V D", "copy, cut, paste, duplicate"),
              ("Ctrl+Del", "clear everything"),
              ("Alt+drag", "drag a copy"), ("Ctrl while dragging", "no snapping"),
              ("Ctrl+G  Ctrl+Shift+G", "group, ungroup"), ("Ctrl+[  Ctrl+]", "send back, bring forward"),
              ("Shift+Alt+C", "copy as a picture"),
              ("Ctrl+V", "also pastes pictures and picture files"), ("arrows", "nudge (Shift: further)"),
              ("Esc", "stop, deselect; twice: close")]),
]


def paint_icon(cr, spec, color):
    """Icons are 20 x 20, see TOOLS."""
    cr.set_source_rgba(*color)
    cr.set_line_width(1.4)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    words, i = spec.split(), 0
    while i < len(words):
        op, first = words[i][0], words[i][1:]
        n = {"M": 2, "L": 2, "C": 6, "O": 4, "W": 1, "F": 0}[op]
        v = [float(x) for x in [first, *words[i + 1:i + n]] if x]
        i += max(n, 1)
        if op == "M":
            cr.move_to(*v)
        elif op == "L":
            cr.line_to(*v)
        elif op == "C":
            cr.curve_to(*v)
        elif op == "W":
            cr.set_line_width(v[0])
        elif op == "F":
            cr.fill_preserve()
        else:
            cr.save()
            cr.translate(v[0], v[1])
            cr.scale(v[2], v[3])
            cr.new_sub_path()
            cr.arc(0, 0, 1, 0, math.tau)
            cr.restore()
    cr.stroke()


def set_class(widget, name, on):
    ctx = widget.get_style_context()
    (ctx.add_class if on else ctx.remove_class)(name)


class TextHistory:
    """Undo and redo for a text buffer. Typing in one go is one step."""

    def __init__(self, buf, changed):
        self.buf, self.changed = buf, changed
        self.done, self.undone = [], []
        self.last = (self.text(), buf.props.cursor_position)
        self.when = 0
        self.handler = buf.connect("changed", self._on_changed)

    def text(self):
        return self.buf.get_text(*self.buf.get_bounds(), True)

    def _on_changed(self, _buf):
        now = time.monotonic()
        if now - self.when > 0.6 or not self.done:
            self.done.append(self.last)
            del self.done[:-200]
        self.when = now
        self.undone.clear()
        self.last = (self.text(), self.buf.props.cursor_position)
        self.changed()

    def step(self, back):
        source, target = (self.done, self.undone) if back else (self.undone, self.done)
        if not source:
            return
        target.append((self.text(), self.buf.props.cursor_position))
        self.last = source.pop()
        self.buf.handler_block(self.handler)
        self.buf.set_text(self.last[0])
        self.buf.place_cursor(self.buf.get_iter_at_offset(self.last[1]))
        self.buf.handler_unblock(self.handler)
        self.when = 0
        self.changed()


def plain_key(widget, ev):
    """The key on the first layout (us), so shortcuts work in Hebrew too."""
    keymap = Gdk.Keymap.get_for_display(widget.get_display())
    ok, keyval, *_ = keymap.translate_keyboard_state(
        ev.hardware_keycode, Gdk.ModifierType(0), 0)
    return keyval if ok else ev.keyval


class Board(Gtk.Window):
    def __init__(self, app, scene, papers, home):
        """home: the desktop position of the board's top left corner."""
        super().__init__(type=Gtk.WindowType.TOPLEVEL if WAYLAND else Gtk.WindowType.POPUP)
        self.set_wmclass("sticky-board", "Sticky-board")
        self.app, self.scene, self.papers, self.home = app, scene, papers, home
        self.colors = palette()
        self.set_visual(self.get_screen().get_rgba_visual() or self.get_visual())
        self.set_app_paintable(True)
        self.clear = False
        self.set_title("frosted")       # picom blurs behind it only with this title

        self.tool, self.locked = "select", False
        self.style = {k: sk.DEFAULTS[k] for k in (
            "stroke", "fill", "fillstyle", "width", "dash", "rough", "round", "opacity", "size")}
        self.style["color"] = next((e.color for e in reversed(scene.els.values())
                                    if e.type == "note"), 0)
        self.sel = set()
        self.ox, self.oy, self.zoom = *home, 1.0
        self.act = None              # what the pointer is doing: a dict with a kind
        self.editing = self.editor = None
        self.pointer = (0, 0)        # on the screen
        self.space = False
        self.target = None           # what an arrow would attach to
        self.guides = []
        self.trail = []
        self.trail_id = 0
        self.layers, self.layers_for = None, None
        self.changes = 0
        self.escaped = 0             # when Esc last had nothing to do

        self.css = Gtk.CssProvider()
        self.css.load_from_data(self._css().encode())
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), self.css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.connect("destroy", self._on_destroy)

        self.canvas = Gtk.DrawingArea()
        self.canvas.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK
            | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
            | Gdk.EventMask.ENTER_NOTIFY_MASK)
        self.canvas.connect("draw", self._on_draw)
        self.canvas.connect("size-allocate", lambda *_: GLib.idle_add(
            lambda: self.app.board is self and self.refresh() and False))
        self.canvas.connect("button-press-event", self._on_press)
        self.canvas.connect("button-release-event", self._on_release)
        self.canvas.connect("motion-notify-event", self._on_motion)
        self.canvas.connect("enter-notify-event", self._on_enter)
        self.canvas.connect("scroll-event", self._on_scroll)
        self.connect("key-press-event", self._on_key)
        self.connect("key-release-event", self._on_key_up)

        self.sheet = Gtk.Overlay()
        self.sheet.add(self.canvas)
        self.fixed = Gtk.Fixed()     # holds the text being edited
        self.sheet.add_overlay(self.fixed)
        self.sheet.set_overlay_pass_through(self.fixed, True)
        self._build_islands()
        self.add(self.sheet)
        self.sheet.show_all()
        self.help.hide()
        self.set_tool("select")

    def _css(self):
        css = CSS.format(**self.colors)
        for name, (light, _dark, fill, _) in sk.COLORS.items():
            css += (f".island button.swatch.stroke-{name} {{ background-color: {light}; }}\n"
                    f".island button.swatch.fill-{name} {{ background-color: {fill}; }}\n")
        return css + "".join(f".island button.swatch.color-{i} {{ background-color: {c}; }}\n"
                             for i, c in enumerate(self.papers))

    def _on_destroy(self, _w):
        Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), self.css)
        if self.trail_id:
            GLib.source_remove(self.trail_id)
            self.trail_id = 0

    # --- toolbar and panels -----------------------------------------------

    def _icon(self, spec, size=20):
        area = Gtk.DrawingArea()
        area.set_size_request(size, size)

        def paint(w, cr):
            c = w.get_style_context().get_color(w.get_state_flags())
            cr.scale(size / 20, size / 20)
            paint_icon(cr, spec, (c.red, c.green, c.blue, c.alpha))
        area.connect("draw", paint)
        return area

    def _button(self, icon, tip, action, key=""):
        b = Gtk.Button(can_focus=False, tooltip_text=tip)
        if key:
            box = Gtk.Overlay()
            box.add(self._icon(icon))
            number = Gtk.Label(label=key, halign=Gtk.Align.END, valign=Gtk.Align.END)
            number.get_style_context().add_class("key")
            icon_box = Gtk.Box()
            icon_box.set_size_request(26, 22)
            box.add_overlay(number)
            icon_box.pack_start(box, True, True, 0)
            b.add(icon_box)
        else:
            b.add(self._icon(icon))
        b.connect("clicked", lambda *_: action())
        return b

    def _island(self, child, halign, valign, *classes):
        # an event box, so clicks on it don't reach the canvas
        box = Gtk.EventBox(halign=halign, valign=valign, margin=12)
        for c in ("island", *classes):
            box.get_style_context().add_class(c)
        box.add(child)
        self.sheet.add_overlay(box)
        return box

    def _build_islands(self):
        start, mid, end = Gtk.Align.START, Gtk.Align.CENTER, Gtk.Align.END
        row = Gtk.Box(spacing=2)
        self.lock = self._button(ICONS["lock"], "Keep the tool after drawing  (Q)", self.toggle_lock)
        row.pack_start(self.lock, False, False, 0)
        self.tool_buttons = {}
        for name, key, number, icon, _ in TOOLS:
            label = {"rect": "Rectangle", "note": "Sticky note"}.get(name, name.capitalize())
            keys = " or ".join(filter(None, (key.upper(), number)))
            b = self._button(icon, f"{label}  ({keys})", lambda n=name: self.set_tool(n),
                             number or key.upper())
            self.tool_buttons[name] = b
            row.pack_start(b, False, False, 0)
        self._island(row, mid, start)

        self.hint = Gtk.Label(halign=mid, valign=start, margin_top=66)
        self.hint.get_style_context().add_class("hint")
        self.sheet.add_overlay(self.hint)
        self.sheet.set_overlay_pass_through(self.hint, True)

        row = Gtk.Box(spacing=2)
        self.glass = self._button(ICONS["glass"], "See the screen clearly  (B)", self.toggle_clear)
        help_ = Gtk.Button(label=" ? ", can_focus=False, tooltip_text="Shortcuts  (?)")
        help_.connect("clicked", lambda *_: self.toggle_help())
        for b in (self.glass, self._button(ICONS["photo"], "Copy as a picture  (Shift+Alt+C)",
                                           self.copy_picture),
                  help_, self._button(ICONS["close"], "Close  (Esc twice)", self.app.back)):
            row.pack_start(b, False, False, 0)
        self._island(row, end, start)

        row = Gtk.Box(spacing=2)
        minus, plus = Gtk.Button(label=" − ", can_focus=False), Gtk.Button(label=" + ", can_focus=False)
        self.percent = Gtk.Button(label="100%", can_focus=False,
                                  tooltip_text="Back to the desktop view  (Ctrl+0)")
        minus.connect("clicked", lambda *_: self.zoom_by(1 / 1.2))
        plus.connect("clicked", lambda *_: self.zoom_by(1.2))
        self.percent.connect("clicked", lambda *_: self.go_home())
        self.undo_b = self._button(ICONS["undo"], "Undo  (Ctrl+Z)", lambda: self.step(True))
        self.redo_b = self._button(ICONS["redo"], "Redo  (Ctrl+Shift+Z)", lambda: self.step(False))
        self.clear_b = self._button(ICONS["trash"], "Clear everything  (Ctrl+Del)", self.clear_all)
        self.lost = Gtk.Button(label="Show everything", can_focus=False, no_show_all=True)
        self.lost.connect("clicked", lambda *_: self.show_all_content())
        for b in (minus, self.percent, plus, self.undo_b, self.redo_b, self.clear_b, self.lost):
            row.pack_start(b, False, False, 0)
        self._island(row, start, end)

        # on a note's own canvas: which note, and the way back
        row = Gtk.Box(spacing=4)
        self.note_name = Gtk.Label(margin_end=6)
        row.pack_start(self._button(ICONS["left"], "Done  (Esc twice)", self.app.back), False, False, 0)
        row.pack_start(self.note_name, False, False, 0)
        self.note_island = self._island(row, start, start)
        row.show_all()
        self.note_island.set_no_show_all(True)

        self._build_panel()

        grid = Gtk.Grid(margin=10)
        line = 0
        for title, keys in HELP:
            head = Gtk.Label(label=title, xalign=0)
            head.get_style_context().add_class("head")
            grid.attach(head, 0, line, 2, 1)
            for k, what in keys:
                line += 1
                left = Gtk.Label(label=k, xalign=0)
                left.get_style_context().add_class("keys")
                grid.attach(left, 0, line, 1, 1)
                grid.attach(Gtk.Label(label=what, xalign=0), 1, line, 1, 1)
            line += 1
        self.help = self._island(grid, mid, mid, "help")

    def _build_panel(self):
        """The properties on the left. Each part shows only where it applies."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin=5)
        self.parts, self.options = {}, []

        def part(name, title, widgets):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, no_show_all=True)
            head = Gtk.Label(label=title, xalign=0)
            head.get_style_context().add_class("title")
            row = Gtk.Box(spacing=1)
            for w in widgets:
                row.pack_start(w, isinstance(w, Gtk.Scale), isinstance(w, Gtk.Scale), 0)
            for w in (head, row):
                w.show_all()
                col.pack_start(w, False, False, 0)
            box.pack_start(col, False, False, 0)
            self.parts[name] = col

        def option(b, key, value):
            self.options.append((b, key, value))
            return b

        def swatch(key, value, tip):
            b = Gtk.Button(can_focus=False, tooltip_text=tip, valign=Gtk.Align.CENTER)
            b.get_style_context().add_class("swatch")
            b.get_style_context().add_class("none" if value == "none" else f"{key}-{value}")
            b.connect("clicked", lambda *_: self.restyle(**{key: value}))
            return option(b, key, value)

        def choice(key, value, icon, tip):
            return option(self._button(ICONS[icon], tip, lambda: self.restyle(**{key: value})),
                          key, value)

        part("color", "Paper", [swatch("color", i, f"Paper {i + 1}")
                                for i in range(len(self.papers))])
        part("inside", "Its own canvas", [
            self._button(ICONS["inside"], "Draw inside this note", self.enter_note)])
        part("stroke", "Stroke", [swatch("stroke", c, c.capitalize()) for c in sk.COLORS])
        part("fill", "Fill", [swatch("fill", c, c.capitalize()) for c in ("none", *sk.COLORS)])
        part("fillstyle", "Fill style", [
            choice("fillstyle", "hachure", "hachure", "Hatched"),
            choice("fillstyle", "cross", "cross", "Cross-hatched"),
            choice("fillstyle", "solid", "solid", "Solid")])
        part("width", "Stroke width", [choice("width", 1, "thin", "Thin"),
                                       choice("width", 2, "medium", "Normal"),
                                       choice("width", 4, "thick", "Bold")])
        part("dash", "Stroke style", [choice("dash", "solid", "line", "Solid"),
                                      choice("dash", "dashed", "dashed", "Dashed"),
                                      choice("dash", "dotted", "dotted", "Dotted")])
        part("rough", "Sloppiness", [choice("rough", 0, "neat", "Architect"),
                                     choice("rough", 1, "artist", "Artist"),
                                     choice("rough", 2, "wild", "Cartoonist")])
        part("round", "Edges", [choice("round", False, "sharp", "Sharp"),
                                choice("round", True, "soft", "Round")])
        sizes = []
        for text, size in (("S", 16), ("M", 20), ("L", 28), ("XL", 40)):
            b = Gtk.Button(label=f" {text} ", can_focus=False)
            b.connect("clicked", lambda *_, s=size: self.restyle(size=s))
            sizes.append(option(b, "size", size))
        part("size", "Font size", sizes)
        self.opacity = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 10, 100, 10)
        self.opacity.set_draw_value(False)
        self.opacity.set_can_focus(False)
        self.opacity.connect("value-changed", self._on_opacity)
        part("opacity", "Opacity", [self.opacity])
        part("layers", "Layers", [
            self._button(ICONS["back"], "To the back  (Ctrl+Shift+[)", lambda: self.reorder("back")),
            self._button(ICONS["down"], "Backward  (Ctrl+[)", lambda: self.reorder("down")),
            self._button(ICONS["up"], "Forward  (Ctrl+])", lambda: self.reorder("up")),
            self._button(ICONS["front"], "To the front  (Ctrl+Shift+])", lambda: self.reorder("front"))])
        part("actions", "Actions", [
            self._button(ICONS["copy"], "Duplicate  (Ctrl+D)", self.duplicate),
            self._button(ICONS["group"], "Group or ungroup  (Ctrl+G)", self.toggle_group),
            self._button(ICONS["trash"], "Delete  (Del)", self.delete)])
        self.panel = self._island(box, Gtk.Align.START, Gtk.Align.CENTER)
        self.panel.set_no_show_all(True)
        box.show()

    def refresh(self):
        """Show what fits the tool and the selection."""
        els = [self.scene.els[i] for i in self.sel if i in self.scene.els]
        kinds = {e.type for e in els} or ({self.tool} & set(sk.TYPES))
        text = "text" in kinds or any(e.text and e.type != "note" for e in els)
        shown = {
            "color": "note" in kinds, "stroke": kinds - {"note", "image"}, "fill": kinds & set(sk.BOXES),
            "width": kinds - {"note", "text", "image"}, "dash": kinds & {*sk.BOXES, *sk.LINES},
            "rough": kinds & {*sk.BOXES, *sk.LINES},
            "round": kinds & {"rect", "diamond", "image", *sk.LINES}, "size": text,
            "opacity": kinds, "layers": els, "actions": els,
            "inside": len(els) == 1 and "note" in kinds}
        now = {k: self._value(k, els) for k in (*self.style,)}
        shown["fillstyle"] = shown["fill"] and now["fill"] != "none"
        for name, part in self.parts.items():
            part.set_visible(bool(shown[name]))
        self.panel.set_visible(bool(kinds) and self.act is None and not self.editing)
        for b, key, value in self.options:
            set_class(b, "on", now[key] == value)
        self.opacity.handler_block_by_func(self._on_opacity)
        self.opacity.set_value(now["opacity"] or 100)
        self.opacity.handler_unblock_by_func(self._on_opacity)
        for name, b in self.tool_buttons.items():
            set_class(b, "on", name == self.tool)
        set_class(self.lock, "on", self.locked)
        set_class(self.glass, "on", self.clear)
        self.undo_b.set_sensitive(bool(self.scene.done))
        self.redo_b.set_sensitive(bool(self.scene.undone))
        self.clear_b.set_sensitive(bool(self.scene.els))
        self.percent.set_label(f"{self.zoom * 100:.0f}%")
        self.hint.set_text("Esc or a click elsewhere when done" if self.editing
                           else "Click for the next point. Enter or double-click to finish"
                           if self.act and self.act["kind"] == "chain" else HINTS[self.tool])
        self._check_lost()

    def _value(self, key, els):
        """The value the selection has in common, or None if it differs."""
        users = {"color": ("note",), "fill": sk.BOXES, "stroke": set(sk.TYPES) - {"note", "image"}}
        values = {e[key] for e in els if e.type in users.get(key, sk.TYPES)}
        return values.pop() if len(values) == 1 else None if values else self.style[key]

    def _check_lost(self):
        """Offer the way back if nothing is in view."""
        a = self.canvas.get_allocation()
        x0, y0 = self.ox, self.oy
        x1, y1 = x0 + a.width / self.zoom, y0 + a.height / self.zoom
        seen = not self.scene.els or a.width < 200
        for e in self.scene.els.values():
            b = sk.bounds(e) if not seen else None
            if b and b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0:
                seen = True
        self.lost.set_visible(not seen)

    def load(self, scene, note=None):
        """Show another canvas: the shared one, or the one inside a note."""
        self.scene, self.sel, self.target, self.guides = scene, set(), None, []
        if note:
            title = (note.text.strip().splitlines() or ["Note"])[0]
            self.note_name.set_text(title[:28] + ("…" if len(title) > 28 else ""))
        self.note_island.set_visible(bool(note))
        self.ox, self.oy, self.zoom = *self.home, 1.0
        self.set_tool("pen" if note and not scene.els else "select")
        if note and scene.els:
            # the size is only known once the board is on the screen
            GLib.idle_add(lambda: self.scene is scene and self.app.board is self
                          and self.show_all_content() and False)

    def enter_note(self, i=None):
        i = i or next(iter(self.sel))
        self.finish()
        self.app.enter_note(i)

    def set_tool(self, name):
        self.finish_edit()
        if self.act and self.act["kind"] == "chain":
            self.finish_line()
        self.tool = name
        if name != "select":
            self.sel.clear()
        self.target = None
        self.set_cursor(CURSORS.get(name, "crosshair"))
        self.changed()

    def toggle_lock(self):
        self.locked = not self.locked
        self.refresh()

    def toggle_clear(self):
        self.clear = not self.clear
        self.set_title("clear" if self.clear else "frosted")
        self.changed()

    def toggle_help(self):
        self.help.set_visible(not self.help.get_visible())

    def set_cursor(self, name):
        win = self.canvas.get_window()
        if win and getattr(self, "cursor", None) != name:
            self.cursor = name
            win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name))

    # --- view -------------------------------------------------------------

    def to_board(self, x, y):
        return self.ox + x / self.zoom, self.oy + y / self.zoom

    def to_screen(self, x, y):
        return (x - self.ox) * self.zoom, (y - self.oy) * self.zoom

    def size(self):
        a = self.canvas.get_allocation()
        return a.width, a.height

    def moved_view(self):
        # whole pixels, so the picture can be shifted instead of drawn again
        self.ox = round(self.ox * self.zoom) / self.zoom
        self.oy = round(self.oy * self.zoom) / self.zoom
        self.place_editor()
        self.refresh()
        self.canvas.queue_draw()

    def zoom_by(self, factor, at=None):
        w, h = self.size()
        x, y = at or (w / 2, h / 2)
        bx, by = self.to_board(x, y)
        self.zoom = max(ZOOM[0], min(self.zoom * factor, ZOOM[1]))
        if abs(self.zoom - 1) < 0.03:
            self.zoom = 1.0
        self.ox, self.oy = bx - x / self.zoom, by - y / self.zoom
        self.moved_view()

    def go_home(self):
        self.ox, self.oy, self.zoom = *self.home, 1.0
        self.moved_view()

    def show_all_content(self):
        if not self.scene.els:
            return
        x0, y0, x1, y1 = sk.bounds_all(self.scene.els.values())
        w, h = self.size()
        self.zoom = max(ZOOM[0], min((w - 160) / max(x1 - x0, 1), (h - 200) / max(y1 - y0, 1), 1))
        self.ox = (x0 + x1) / 2 - w / 2 / self.zoom
        self.oy = (y0 + y1) / 2 - h / 2 / self.zoom
        self.moved_view()

    def _on_scroll(self, _w, ev):
        dx, dy = {Gdk.ScrollDirection.UP: (0, -1), Gdk.ScrollDirection.DOWN: (0, 1),
                  Gdk.ScrollDirection.LEFT: (-1, 0), Gdk.ScrollDirection.RIGHT: (1, 0)
                  }.get(ev.direction, (ev.delta_x, ev.delta_y))
        if ev.state & CTRL:
            self.zoom_by(1.12 ** -dy, (ev.x, ev.y))
        else:
            if ev.state & SHIFT and not dx:
                dx, dy = dy, 0
            self.ox += dx * 60 / self.zoom
            self.oy += dy * 60 / self.zoom
            self.moved_view()
        return True

    # --- drawing ----------------------------------------------------------

    def changed(self):
        """Something else than the element being dragged looks different."""
        self.changes += 1
        self.refresh()
        self.canvas.queue_draw()

    def _active(self):
        """What changes while the pointer moves: drawn separately, the rest is cached."""
        ids = set(self.act.get("ids", ())) if self.act else set()
        if self.editing:
            ids.add(self.editing)
        if ids:      # arrows attached to them move too
            ids.update(e.id for e in self.scene.els.values()
                       if any(b and b["id"] in ids for b in (e.start, e.end)))
        return ids

    def _prepare(self, cr):
        cr.scale(self.zoom, self.zoom)
        cr.translate(-self.ox, -self.oy)

    def _visible(self, e, area):
        x0, y0, x1, y1 = sk.bounds(e)
        m = 14 + e.width * 3
        if e.text and e.type in sk.LINES:
            m += e.size * len(e.text)
        return x0 - m < area[2] and x1 + m > area[0] and y0 - m < area[3] and y1 + m > area[1]

    def _backdrop(self, cr, w, h):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(*sk.rgb(self.colors["bg"]), 0.0 if self.clear else 0.84)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.clear:
            return
        step = 24 * self.zoom
        while step < 16:
            step *= 2
        # one row of dots, painted for each line: much faster than a repeated pattern
        row = cr.get_target().create_similar(cairo.CONTENT_COLOR_ALPHA, w, 2)
        c = cairo.Context(row)
        c.set_source_rgba(*sk.rgb(self.colors["fg"]), 0.16)
        left, top = round(self.ox * self.zoom), round(self.oy * self.zoom)
        for k in range(math.floor(left / step), math.ceil((left + w) / step) + 1):
            c.rectangle(math.floor(k * step) - left, 0, 2, 2)
        c.fill()
        for k in range(math.floor(top / step), math.ceil((top + h) / step) + 1):
            cr.set_source_surface(row, 0, math.floor(k * step) - top)
            cr.paint()

    def _render_layers(self, active, shift=None):
        """The elements below the active ones, and those above them. shift: only the
        view moved, by that many pixels, so just draw what came into view."""
        w, h = self.size()
        strips = [(0, 0, w, h)]
        if shift:
            dx, dy = shift
            strips = [s for s in ((w + dx if dx < 0 else 0, 0, abs(dx), h),
                                  (0, h + dy if dy < 0 else 0, w, abs(dy))) if s[2] and s[3]]
        areas = [(*self.to_board(x, y), *self.to_board(x + sw, y + sh)) for x, y, sw, sh in strips]
        win = self.canvas.get_window()
        paper = self.scene.on_paper()
        old, self.layers = self.layers, []
        cr = None
        for e in (None, *self.scene.els.values()):
            if e is None or (e.id in active and len(self.layers) == 1):
                surface = win.create_similar_surface(cairo.CONTENT_COLOR_ALPHA, w, h)
                cr = cairo.Context(surface)
                if shift:
                    cr.set_source_surface(old[len(self.layers)], *shift)
                    cr.paint()
                    for strip in strips:
                        cr.rectangle(*strip)
                    cr.clip()
                if e is None:
                    self._backdrop(cr, w, h)
                self._prepare(cr)
                self.layers.append(surface)
            if e is not None and e.id not in active and any(self._visible(e, a) for a in areas):
                sk.draw(cr, e, self.papers, e.id in paper)

    def _on_draw(self, _w, cr):
        active = self._active()
        key = (self.changes, frozenset(active), self.size(), self.zoom)
        view = (round(self.ox * self.zoom), round(self.oy * self.zoom))
        if (key, view) != self.layers_for:
            shift = None
            if self.layers_for and key == self.layers_for[0]:
                (ax, ay), (bx, by) = self.layers_for[1], view
                if abs(ax - bx) < key[2][0] and abs(ay - by) < key[2][1]:
                    shift = (ax - bx, ay - by)
            self._render_layers(active, shift)
            self.layers_for = (key, view)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(self.layers[0])
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.save()
        self._prepare(cr)
        if active:
            paper = self.scene.on_paper()
            doomed = self.act["ids"] if self.act and self.act["kind"] == "erase" else ()
            for i, e in self.scene.els.items():
                if i in active:
                    sk.draw(cr, e, self.papers, i in paper, i == self.editing,
                            0.25 if i in doomed else 1)
        cr.restore()
        for surface in self.layers[1:]:
            cr.set_source_surface(surface)
            cr.paint()
        self._draw_marks(cr)
        return False

    def _draw_marks(self, cr):
        """Selection, handles, guides, eraser and laser: not part of the drawing."""
        accent = sk.rgb(self.colors["primary"])
        cr.set_line_width(1.2)
        cr.set_source_rgb(*accent)

        def ring(points, close=True):
            for p in points:
                cr.line_to(*self.to_screen(*p))
            if close:
                cr.close_path()

        els = [self.scene.els[i] for i in self.sel if i in self.scene.els]
        if self.target and self.target in self.scene.els:
            cr.save()
            cr.set_line_width(5)
            cr.set_source_rgba(*accent, 0.45)
            ring(sk.outline(self.scene.els[self.target]))
            cr.stroke()
            cr.restore()
        if els and not self.editing:
            if len(els) > 1:
                for e in els:
                    ring(self._frame(e, 3))
                    cr.stroke()
                cr.set_dash([4, 4])
                x0, y0, x1, y1 = self._sel_box()
                ring([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                cr.stroke()
                cr.set_dash([])
            elif els[0].type not in sk.LINES:
                ring(self._frame(els[0], 5))
                cr.stroke()
            if not self.act or self.act["kind"] not in ("move", "erase"):
                for name, x, y in self.handles():
                    if name in ("turn",) or name[0] in "pm" and name[1:].isdigit():
                        cr.arc(x, y, 3.5 if name[0] == "m" else 5, 0, math.tau)
                    else:
                        sk.rounded(cr, x - 4.5, y - 4.5, 9, 9, 2.5)
                    cr.set_source_rgb(*sk.rgb(self.colors["bg"]))
                    cr.fill_preserve()
                    cr.set_source_rgba(*accent, 0.5 if name[0] == "m" else 1)
                    cr.stroke()
        for ax, ay, bx, by in self.guides:
            cr.set_source_rgb(1, 0.42, 0.42)
            cr.set_line_width(1)
            cr.move_to(*self.to_screen(ax, ay))
            cr.line_to(*self.to_screen(bx, by))
            cr.stroke()
        if self.act and self.act["kind"] == "marquee":
            (ax, ay), (bx, by) = self.act["from"], self.act["to"]
            ring([(ax, ay), (bx, ay), (bx, by), (ax, by)])
            cr.set_source_rgba(*accent, 0.12)
            cr.fill_preserve()
            cr.set_source_rgb(*accent)
            cr.set_line_width(1)
            cr.stroke()
        if self.tool == "eraser":
            cr.arc(*self.pointer, 8, 0, math.tau)
            cr.set_source_rgba(1, 1, 1, 0.25)
            cr.fill_preserve()
            cr.set_source_rgb(1, 1, 1)
            cr.stroke()
        now = time.monotonic()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for a, b in zip(self.trail, self.trail[1:]):
            life = 1 - (now - b[2]) / 0.9
            if life <= 0 or b[3]:      # b[3]: the first point of a new trail
                continue
            for width, color, alpha in ((11, (1, 0.15, 0.2), 0.22), (4, (1, 0.25, 0.3), 1)):
                cr.set_line_width(width * life)
                cr.set_source_rgba(*color, alpha)
                cr.move_to(*self.to_screen(*a[:2]))
                cr.line_to(*self.to_screen(*b[:2]))
                cr.stroke()

    # --- selection and handles --------------------------------------------

    def _frame(self, e, pad):
        """The corners around an element, turned with it."""
        p = pad / self.zoom
        cx, cy = sk.center(e)
        return [sk.turn(x, y, cx, cy, e.angle) for x, y in (
            (e.x - p, e.y - p), (e.x + e.w + p, e.y - p),
            (e.x + e.w + p, e.y + e.h + p), (e.x - p, e.y + e.h + p))]

    def _sel_box(self):
        return sk.bounds_all([self.scene.els[i] for i in self.sel])

    def handles(self):
        """Name and screen position. p1: a point of a line, m1: between two points."""
        els = [self.scene.els[i] for i in self.sel if i in self.scene.els]
        if not els:
            return []
        if len(els) == 1 and els[0].type in sk.LINES:
            pts = sk.absolute(els[0])
            out = [(f"p{i}", *self.to_screen(*p)) for i, p in enumerate(pts)]
            path = sk.outline(els[0])
            for i in range(len(pts) - 1):
                k = len(path) - 1
                k = (2 * i + 1) * k // (2 * (len(pts) - 1)) if k > len(pts) - 1 else None
                mid = path[k] if k else tuple((a + b) / 2 for a, b in zip(pts[i], pts[i + 1]))
                if math.dist(pts[i], pts[i + 1]) * self.zoom > 40:
                    out.insert(0, (f"m{i}", *self.to_screen(*mid)))
            return out
        if len(els) == 1:
            e = els[0]
            pad = 5 / self.zoom
            x0, y0, x1, y1 = e.x - pad, e.y - pad, e.x + e.w + pad, e.y + e.h + pad
            c, angle = sk.center(e), e.angle
        else:
            (x0, y0, x1, y1), c, angle, e = self._sel_box(), (0, 0), 0, None
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        spots = [("nw", x0, y0), ("ne", x1, y0), ("se", x1, y1), ("sw", x0, y1)]
        if e and e.type == "image":
            pass                 # only corners: the sides would distort it
        elif e and (y1 - y0) * self.zoom > 50:
            spots += [("e", x1, my), ("w", x0, my)]
        if e and e.type not in ("text", "image") and (x1 - x0) * self.zoom > 50:
            spots += [("n", mx, y0), ("s", mx, y1)]
        elif e and e.type == "text" and (y1 - y0) * self.zoom <= 50:
            spots += [("e", x1, my), ("w", x0, my)]
        if e and e.type != "note":
            spots.append(("turn", mx, y0 - 22 / self.zoom))
        return [(name, *self.to_screen(*sk.turn(x, y, *c, angle))) for name, x, y in spots]

    def handle_at(self, x, y):
        best = min(((math.hypot(x - hx, y - hy), name) for name, hx, hy in self.handles()),
                   default=(99, None))
        return best[1] if best[0] <= 9 else None

    def element_at(self, x, y, want=lambda e: True):
        return self.scene.at(x, y, 7 / self.zoom, want)

    def select(self, ids):
        self.sel = {i for i in self.scene.with_groups(ids) if i in self.scene.els}

    # --- pointer ----------------------------------------------------------

    def _on_press(self, _w, ev):
        if ev.type == Gdk.EventType._2BUTTON_PRESS and ev.button == 1:
            self._double_click(ev)
            return True
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return True
        self.pointer = (ev.x, ev.y)
        x, y = self.to_board(ev.x, ev.y)
        if self.help.get_visible():
            self.help.hide()
        if ev.button == 2 or (ev.button == 1 and (self.space or self.tool == "hand")):
            if not self.act:
                self.act = {"kind": "pan", "at": (ev.x, ev.y), "view": (self.ox, self.oy),
                            "button": ev.button}
                self.set_cursor("grabbing")
            return True
        if ev.button != 1:
            return True
        if self.act:
            if self.act["kind"] == "chain":
                self._chain_point(x, y, ev.state)
            return True
        was_editing = self.editing
        self.finish_edit()
        if self.tool == "select":
            self._press_select(x, y, ev)
        elif self.tool == "text":
            old = self.element_at(x, y, lambda e: e.type == "text")
            if old or not was_editing:
                self.write(old.id if old else self.new_text(x, y))
            else:
                self.used()
        elif self.tool == "eraser":
            self.act = {"kind": "erase", "ids": set(), "last": (x, y)}
            self._erase(x, y)
        elif self.tool == "laser":
            self.act = {"kind": "laser"}
            self.trail.append((x, y, time.monotonic(), True))
            if not self.trail_id:
                self.trail_id = GLib.timeout_add(16, self._fade_trail)
        else:
            self._press_draw(x, y)
        self.refresh()
        self.canvas.queue_draw()
        return True

    def _press_select(self, x, y, ev):
        shift = bool(ev.state & SHIFT)
        handle = self.handle_at(ev.x, ev.y)
        if handle:
            ids = self.scene.with_riders(self.sel) if len(self.sel) > 1 else set(self.sel)
            self.act = {"kind": "handle", "name": handle, "from": (x, y), "ids": ids,
                        "old": {i: self.scene.els[i] for i in ids}, "box": self._sel_box()}
            return
        e = self.element_at(x, y)
        click = None
        if e and shift:
            ids = self.scene.with_groups({e.id})
            self.sel = self.sel - ids if e.id in self.sel else self.sel | ids
        elif e and e.id not in self.sel:
            self.select({e.id})
        elif e:
            click = e.id         # already selected: a click without a drag selects only it
        elif self.sel and not shift:
            x0, y0, x1, y1 = self._sel_box()
            if len(self.sel) < 2 or not (x0 <= x <= x1 and y0 <= y <= y1):
                self.sel.clear()
        if self.sel and (e or not shift) and (not e or e.id in self.sel):
            self.act = {"kind": "press", "from": (x, y), "click": click}
        elif not e:
            self.act = {"kind": "marquee", "from": (x, y), "to": (x, y), "keep": set(self.sel)}

    def _press_draw(self, x, y):
        s = self.style
        if self.tool == "note":
            e = sk.make("note", x=x, y=y, w=1.0, h=1.0, color=s["color"], opacity=s["opacity"])
        else:
            keys = ("stroke", "fill", "fillstyle", "width", "dash", "rough", "round", "opacity", "size")
            e = sk.make(self.tool, x=x, y=y, **{k: s[k] for k in keys})
        if self.tool == "pen":
            e = sk.with_points(e, [(x, y)])
            # every motion counts for a smooth stroke, not one per frame
            self.canvas.get_window().set_event_compression(False)
        elif self.tool in sk.LINES:
            on = self.scene.target_at(x, y, 10 / self.zoom) if self.tool == "arrow" else None
            e = sk.with_points(e, [(x, y), (x, y)],
                               start=sk.anchor(on, x, y) if on else None)
        self.scene.put(e)
        self.act = {"kind": "draw", "id": e.id, "ids": {e.id}, "from": (x, y),
                    "points": [(x, y)], "on": e.start and e.start["id"]}
        self.sel.clear()

    def _on_motion(self, _w, ev):
        self.pointer = (ev.x, ev.y)
        x, y = self.to_board(ev.x, ev.y)
        act = self.act
        if not act:
            self._hover(x, y, ev)
            return True
        kind = act["kind"]
        if kind == "pan":
            (px, py), (ox, oy) = act["at"], act["view"]
            self.ox, self.oy = ox - (ev.x - px) / self.zoom, oy - (ev.y - py) / self.zoom
            self.moved_view()
            return True
        if kind == "press" and math.dist(self.to_screen(*act["from"]), (ev.x, ev.y)) > 3:
            self._start_move(ev.state)
            act = self.act
            kind = "move"
        if kind == "move":
            self._move(x, y, ev.state)
        elif kind == "marquee":
            act["to"] = (x, y)
            (ax, ay), (bx, by) = act["from"], act["to"]
            x0, x1, y0, y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
            inside = set()
            for e in self.scene.els.values():
                b = sk.bounds(e)
                if b[0] >= x0 and b[1] >= y0 and b[2] <= x1 and b[3] <= y1:
                    inside.add(e.id)
            self.sel = act["keep"] | self.scene.with_groups(inside)
        elif kind == "handle":
            self._drag_handle(x, y, ev.state)
        elif kind == "draw":
            self._draw_to(x, y, ev.state)
        elif kind == "chain":
            self._line_to(x, y, ev.state)
        elif kind == "erase":
            self._erase(x, y)
        elif kind == "laser":
            self.trail.append((x, y, time.monotonic(), False))
        self.canvas.queue_draw()
        return True

    def _on_enter(self, _w, ev):
        self.pointer = (ev.x, ev.y)
        return False

    def _hover(self, x, y, ev):
        if self.space:
            self.set_cursor("grab")
        elif self.tool == "select":
            handle = self.handle_at(ev.x, ev.y)
            if handle:
                self.set_cursor(HANDLE_CURSORS.get(handle, "pointer"))
            else:
                self.set_cursor("move" if self.element_at(x, y) else "default")
        elif self.tool == "arrow":
            on = self.scene.target_at(x, y, 10 / self.zoom)
            if self.target != (on and on.id):
                self.target = on and on.id
                self.canvas.queue_draw()
        elif self.tool == "eraser":
            self.canvas.queue_draw()

    def _on_release(self, _w, ev):
        act = self.act
        if not act or act["kind"] == "chain" or ev.button != act.get("button", 1):
            return True
        x, y = self.to_board(ev.x, ev.y)
        self.act = None
        self.guides = []
        kind = act["kind"]
        if kind == "pan":
            self.set_cursor("grab" if self.space else CURSORS.get(self.tool, "crosshair"))
        elif kind == "press" and act["click"]:
            self.select({act["click"]})
        elif kind == "erase":
            self.scene.remove(self.scene.with_groups(act["ids"]))
        elif kind == "draw":
            self._drawn(act, x, y)
        if kind in ("move", "handle", "erase", "draw") and not self.act and not self.editing:
            self.commit()
        self.target = None
        self.changed()
        return True

    def _double_click(self, ev):
        x, y = self.to_board(ev.x, ev.y)
        if self.act and self.act["kind"] == "chain":
            self.finish_line()
        elif self.tool == "select":
            self.act = None
            if self.editing:
                return
            e = self.element_at(x, y)
            if e is None:       # also the inside of an empty shape
                e = next((e for e in reversed(self.scene.els.values())
                          if e.type in sk.BOXES and sk.inside(x, y, sk.outline(e))), None)
            if e and e.type in ("pen", "image"):
                return
            if e and e.inside and y > e.y + e.h - sk.PREVIEW:
                self.enter_note(e.id)
                return
            self.write(e.id if e else self.new_text(x, y))

    # --- drawing new things -----------------------------------------------

    def _draw_to(self, x, y, state):
        act = self.act
        e = self.scene.els[act["id"]]
        if e.type == "pen":
            px, py = act["points"][-1]
            # follow the hand a bit softer, so the line doesn't tremble
            x, y = px + (x - px) * 0.65, py + (y - py) * 0.65
            if math.hypot(x - px, y - py) * self.zoom >= 1:
                act["points"].append((x, y))
                self.scene.put(sk.with_points(e, act["points"]))
        elif e.type in sk.LINES:
            self._line_to(x, y, state)
        else:
            ax, ay = act["from"]
            w, h = x - ax, y - ay
            if state & SHIFT:
                side = max(abs(w), abs(h))
                w, h = math.copysign(side, w), math.copysign(side, h)
            if state & ALT:
                ax, ay, w, h = ax - w, ay - h, 2 * w, 2 * h
            self.scene.put(e.but(x=min(ax, ax + w), y=min(ay, ay + h), w=abs(w), h=abs(h)))

    def _line_to(self, x, y, state):
        """Move the loose end of a line that is being drawn."""
        act = self.act
        e = self.scene.els[act["id"]]
        px, py = act["points"][-1]
        if state & SHIFT:
            step = math.pi / 12
            angle = round(math.atan2(y - py, x - px) / step) * step
            d = math.hypot(x - px, y - py)
            x, y = px + d * math.cos(angle), py + d * math.sin(angle)
        end = None
        self.target = None
        if e.type == "arrow":
            on = self.scene.target_at(x, y, 10 / self.zoom)
            if on and on.id != act["on"]:
                end, self.target = sk.anchor(on, x, y), on.id
        self.scene.put(sk.with_points(e, [*act["points"], (x, y)], end=end))
        self.scene.relink()

    def _chain_point(self, x, y, state):
        self._line_to(x, y, state)
        e = self.scene.els[self.act["id"]]
        last = sk.absolute(e)[-1]
        if e.end:
            self.finish_line()
        elif math.dist(last, self.act["points"][-1]) * self.zoom > 3:
            self.act["points"].append(last)
        self.canvas.queue_draw()

    def finish_line(self):
        """End a line drawn click by click."""
        act, self.act = self.act, None
        e = self.scene.els[act["id"]]
        if e.end:
            pts = sk.absolute(e)
        else:
            pts = act["points"]
        if len(pts) < 2:
            self.scene.remove([e.id])
        else:
            self.scene.put(sk.with_points(e, pts))
            self.scene.relink()
            self.used({e.id})
        self.target = None
        self.commit()
        self.changed()

    def _drawn(self, act, x, y):
        e = self.scene.els[act["id"]]
        small = math.dist(self.to_screen(*act["from"]), self.to_screen(x, y)) < 5
        if e.type == "pen":
            self.canvas.get_window().set_event_compression(True)
            return               # the pen stays in the hand
        if e.type in sk.LINES:
            if small:            # a click: go on point by point
                self.act = {**act, "kind": "chain"}
                return
        elif e.type == "note":
            if small:
                # the text starts under the pointer
                e = e.but(x=act["from"][0] - 20, y=act["from"][1] - 45, w=NOTE_SIZE[0], h=NOTE_SIZE[1])
            e = e.but(w=max(e.w, sk.NOTE_MIN[0]), h=max(e.h, sk.NOTE_MIN[1]))
            self.scene.put(e.but(hmin=e.h))
            self.used({e.id})
            self.write(e.id)
            return
        elif small or min(e.w, e.h) < 2:
            self.scene.remove([e.id])
            return
        self.used({e.id})

    def used(self, ids=()):
        """After drawing something: back to the arrow, with the new thing selected."""
        if not self.locked:
            self.tool = "select"
            self.sel = set(ids)
            self.set_cursor("default")

    def add_note(self, x, y):
        """A new note at the pointer (sticky-notes new while the board is open)."""
        self.finish_edit()
        x, y = self.to_board(x, y)
        e = sk.make("note", x=x - NOTE_SIZE[0] / 2, y=y - NOTE_SIZE[1] / 2, w=NOTE_SIZE[0],
                    h=NOTE_SIZE[1], hmin=NOTE_SIZE[1], color=self.style["color"])
        self.scene.put(e)
        self.used({e.id})
        self.write(e.id)

    def _erase(self, x, y):
        """Everything between the last position and this one."""
        act = self.act
        ax, ay = act["last"]
        steps = max(1, int(math.hypot(x - ax, y - ay) * self.zoom / 5))
        for k in range(1, steps + 1):
            px, py = ax + (x - ax) * k / steps, ay + (y - ay) * k / steps
            for e in self.scene.els.values():
                if e.id not in act["ids"] and sk.hit(e, px, py, 6 / self.zoom):
                    act["ids"] |= self.scene.with_riders({e.id})
        act["last"] = (x, y)

    def _fade_trail(self):
        now = time.monotonic()
        while self.trail and now - self.trail[0][2] > 0.9:
            self.trail.pop(0)
        self.canvas.queue_draw()
        if self.trail:
            return True
        self.trail_id = 0
        return False

    # --- moving -----------------------------------------------------------

    def _start_move(self, state):
        start = self.act["from"]
        ids = self.scene.with_riders(self.sel)
        if state & ALT:      # leave the originals and drag copies
            new = self.scene.copies(ids)
            chosen = [e.id for i, e in self.scene.els.items() if i in ids]
            self.sel = {n.id for n, old in zip(new, chosen) if old in self.sel}
            self.scene.put(*new)
            ids = {e.id for e in new}
        old = {i: self.scene.els[i] for i in ids}
        for i, e in old.items():     # an arrow dragged away lets go
            for end in ("start", "end"):
                if e[end] and e[end]["id"] not in ids:
                    e = old[i] = e.but(**{end: None})
        box = sk.bounds_all([old[i] for i in self.sel])
        self.act = {"kind": "move", "from": start, "ids": ids, "old": old, "box": box,
                    "others": self._snap_lines(ids)}
        self.set_cursor("move")

    def _snap_lines(self, ids):
        w, h = self.size()
        area = (*self.to_board(0, 0), *self.to_board(w, h))
        return [sk.bounds(e) for i, e in self.scene.els.items()
                if i not in ids and not sk.is_open(e) and self._visible(e, area)]

    def _move(self, x, y, state):
        act = self.act
        dx, dy = x - act["from"][0], y - act["from"][1]
        if state & SHIFT:
            dx, dy = (dx, 0) if abs(dx) > abs(dy) else (0, dy)
        self.guides = []
        if not state & CTRL:
            dx, dy = self._snapped(act["box"], dx, dy, bool(state & SHIFT))
        self.scene.put(*(e.moved(dx, dy) for e in act["old"].values()))
        self.scene.relink()

    def _snapped(self, box, dx, dy, straight):
        """Line up edges and centers with other elements, and show how."""
        x0, y0, x1, y1 = box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy
        near = 6 / self.zoom
        best = {0: (near, 0, None), 1: (near, 0, None)}
        for o in self.act["others"]:
            for axis, mine, his in ((0, (x0, (x0 + x1) / 2, x1), (o[0], (o[0] + o[2]) / 2, o[2])),
                                    (1, (y0, (y0 + y1) / 2, y1), (o[1], (o[1] + o[3]) / 2, o[3]))):
                for a in mine:
                    for b in his:
                        if abs(b - a) < best[axis][0]:
                            best[axis] = (abs(b - a), b - a, (b, o))
        if straight:     # moving along one axis: keep the other
            best = {k: v if (dx, dy)[k] else (0, 0, None) for k, v in best.items()}
        sx, sy = best[0][1], best[1][1]
        y0, y1, x0, x1 = y0 + sy, y1 + sy, x0 + sx, x1 + sx
        if best[0][2]:
            v, o = best[0][2]
            self.guides.append((v, min(y0, o[1]), v, max(y1, o[3])))
        if best[1][2]:
            v, o = best[1][2]
            self.guides.append((min(x0, o[0]), v, max(x1, o[2]), v))
        return dx + sx, dy + sy

    def _drag_handle(self, x, y, state):
        act, name = self.act, self.act["name"]
        if name[0] in "pm" and name[1:].isdigit():
            self._drag_point(x, y, state)
        elif len(act["old"]) > 1:
            self._scale_all(x, y)
        else:
            e = next(iter(act["old"].values()))
            if name == "turn":
                cx, cy = sk.center(e)
                angle = math.atan2(y - cy, x - cx) + math.pi / 2
                step = math.pi / 12
                near = round(angle / step) * step
                if state & SHIFT or abs(angle - round(angle / (math.pi / 2)) * math.pi / 2) < 0.05:
                    angle = near
                self.scene.put(e.but(angle=angle % math.tau))
            else:
                self.scene.put(self._resized(e, x, y, state))
        self.scene.relink()

    def _drag_point(self, x, y, state):
        """Move a point of a line; dragging the middle of a piece bends it."""
        act = self.act
        e = next(iter(act["old"].values()))
        pts, i = sk.absolute(e), int(act["name"][1:])
        if act["name"][0] == "m":
            i += 1
            pts.insert(i, (x, y))
        near = pts[i - 1] if i else pts[1]
        if state & SHIFT:
            step = math.pi / 12
            angle = round(math.atan2(y - near[1], x - near[0]) / step) * step
            d = math.hypot(x - near[0], y - near[1])
            x, y = near[0] + d * math.cos(angle), near[1] + d * math.sin(angle)
        pts[i] = (x, y)
        links = {}
        end = "start" if i == 0 else "end" if i == len(pts) - 1 else None
        self.target = None
        if end and e.type == "arrow":
            other = e["end" if end == "start" else "start"]
            on = self.scene.target_at(x, y, 10 / self.zoom)
            on = on if on and not (other and other["id"] == on.id) else None
            links[end] = sk.anchor(on, x, y) if on else None
            self.target = on and on.id
        self.scene.put(sk.with_points(e, pts, **links))

    def _resized(self, e, x, y, state):
        name = self.act["name"]
        cx, cy = sk.center(e)
        x, y = sk.turn(x, y, cx, cy, -e.angle)
        fx, fy = sk.turn(*self.act["from"], cx, cy, -e.angle)
        left, top, right, bottom = e.x, e.y, e.x + e.w, e.y + e.h
        dx, dy = x - fx, y - fy
        middle = 2 if state & ALT else 1
        if "w" in name:
            left += dx
        if "e" in name:
            right += dx
        if "n" in name:
            top += dy
        if "s" in name:
            bottom += dy
        if middle == 2:
            if "w" in name or "e" in name:
                grow = dx if "e" in name else -dx
                left, right = e.x - grow, e.x + e.w + grow
            if "n" in name or "s" in name:
                grow = dy if "s" in name else -dy
                top, bottom = e.y - grow, e.y + e.h + grow
        # a picture keeps its shape, and Shift lets go of it
        keep = e.type == "text" or bool(state & SHIFT) != (e.type == "image")
        low = (sk.NOTE_MIN if e.type == "note" else
               (min(8, e.w), min(8, e.h)) if e.type == "image" else (2, 2))
        if e.type == "text" and len(name) == 1:
            low = (30, 2)
        w, h = right - left, bottom - top
        if e.type in ("note", "text", "image") or keep:
            w, h = max(w, low[0]), max(h, low[1])
        if keep and len(name) == 2 and e.w and e.h:
            k = max(w / e.w, h / e.h, 6 / e.size if e.type == "text" else 0)
            w, h = e.w * k, e.h * k
        if middle == 2:
            left, top = cx - w / 2, cy - h / 2
        else:
            left = right - w if "w" in name else left
            top = bottom - h if "n" in name else top
        flip_x, flip_y = w < 0, h < 0
        left, top, w, h = min(left, left + w), min(top, top + h), max(abs(w), 1), max(abs(h), 1)
        kw = {}
        if e.points:
            kx, ky = w / (e.w or 1), h / (e.h or 1)
            kw["points"] = tuple(((w - px * kx) if flip_x else px * kx,
                                  (h - py * ky) if flip_y else py * ky) for px, py in e.points)
        elif e.type == "text":
            if len(name) == 2:
                kw["size"] = max(6, round(e.size * w / e.w))
            else:
                kw["wrap"] = True
        elif e.type == "note":
            kw["hmin"] = h
        # the turned element keeps the opposite side in place
        ncx, ncy = sk.turn(left + w / 2, top + h / 2, cx, cy, e.angle)
        new = e.but(x=ncx - w / 2, y=ncy - h / 2, w=w, h=h, **kw)
        return sk.fitted(new) if e.type in ("note", "text") else new

    def _scale_all(self, x, y):
        act = self.act
        x0, y0, x1, y1 = act["box"]
        ax, ay = (x1 if "w" in act["name"] else x0), (y1 if "n" in act["name"] else y0)
        hx, hy = x0 + x1 - ax, y0 + y1 - ay
        k = max((x - ax) / ((hx - ax) or 1), (y - ay) / ((hy - ay) or 1), 0.05)
        new = []
        for e in act["old"].values():
            kw = {"x": ax + (e.x - ax) * k, "y": ay + (e.y - ay) * k, "w": e.w * k, "h": e.h * k}
            if e.points:
                kw["points"] = tuple((px * k, py * k) for px, py in e.points)
            if e.type == "note":
                kw["w"] = max(kw["w"], sk.NOTE_MIN[0])
                kw["h"] = kw["hmin"] = max(kw["h"], sk.NOTE_MIN[1])
            elif e.text:
                kw["size"] = max(4, round(e.size * k))
            e = e.but(**kw)
            new.append(sk.fitted(e) if e.type in ("text", "note") else e)
        self.scene.put(*new)

    # --- writing ----------------------------------------------------------

    def new_text(self, x, y):
        e = sk.make("text", x=x, y=y - self.style["size"] * 0.65, stroke=self.style["stroke"],
                    size=self.style["size"], opacity=self.style["opacity"])
        e = sk.fitted(e)
        self.scene.put(e)
        return e.id

    def write(self, i):
        """Edit the text of an element in place."""
        self.finish_edit()
        e = self.scene.els[i]
        self.editing, self.sel = i, {i}
        view = self.editor = Gtk.TextView(accepts_tab=False)
        view.get_style_context().add_class("board-edit")
        self.edit_css = Gtk.CssProvider()
        view.get_style_context().add_provider(self.edit_css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        wrap = e.type == "note" or e.wrap or e.type in sk.BOXES
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR if wrap else Gtk.WrapMode.NONE)
        if e.type not in ("note", "text"):
            view.set_justification(Gtk.Justification.CENTER)
        buf = view.get_buffer()
        buf.set_text(e.text)
        self.history = TextHistory(buf, self._on_written)
        self.fixed.put(view, 0, 0)
        self.place_editor()
        view.show()
        view.grab_focus()
        if e.type != "note":
            buf.select_range(*buf.get_bounds())
        self.changed()

    def place_editor(self):
        if not self.editing:
            return
        e = self.scene.els[self.editing]
        paper = e.type == "note" or e.id in self.scene.on_paper()
        ink = sk.INK if e.type == "note" else sk.COLORS[e.stroke][paper]
        size = (sk.NOTE_FONT if e.type == "note" else e.size) * self.zoom
        family = ", ".join(f'"{f.strip()}"' for f in sk.FONT.split(","))
        self.edit_css.load_from_data((
            f"textview, textview text {{ font-family: {family}; font-size: {size:.2f}px; "
            f"color: {ink}; caret-color: {ink}; background: none; }}"
            f"textview text selection {{ background-color: alpha({ink}, 0.25); color: {ink}; }}"
        ).encode())
        x, y, w, h = sk.label_box(e)
        if e.type in sk.LINES or (e.type == "text" and not e.wrap):
            # room for the caret and the next letter
            extra = e.size if e.type == "text" else 2 * e.size
            x, w = (x, w + extra) if e.type == "text" else (x - extra / 2, w + extra)
        x, y = self.to_screen(x, y)
        self.editor.set_size_request(math.ceil(w * self.zoom), math.ceil(h * self.zoom))
        self.fixed.move(self.editor, round(x), round(y))

    def _on_written(self):
        e = self.scene.els[self.editing]
        self.scene.put(sk.fitted(e.but(text=self.history.text())))
        self.scene.relink()
        self.place_editor()
        self.canvas.queue_draw()

    def finish_edit(self):
        if not self.editing:
            return
        i, self.editing = self.editing, None
        view, self.editor = self.editor, None
        view.destroy()
        e = self.scene.els.get(i)
        if e and e.type != "note" and e.text != e.text.rstrip():
            e = sk.fitted(e.but(text=e.text.rstrip()))
            self.scene.put(e)
        if e and e.type == "text" and not e.text:
            self.scene.remove([i])
            self.sel.discard(i)
        if self.tool == "text":
            self.used({i} & self.scene.els.keys())
        self.commit()
        self.changed()

    # --- changing the selection -------------------------------------------

    def commit(self):
        self.scene.relink()
        if self.scene.commit():
            self.app.save_soon()

    def restyle(self, **kw):
        """Change the selection, and what is drawn next."""
        self.style.update(kw)
        for i in self.sel:
            e = self.scene.els[i]
            if e.type == "note" and not kw.keys() & {"color", "opacity"}:
                continue
            e = e.but(**kw)
            if "size" in kw and e.type != "note":
                e = sk.fitted(e)
            self.scene.put(e)
        self.commit()
        self.changed()

    def _on_opacity(self, scale):
        self.restyle(opacity=int(scale.get_value()))

    def delete(self):
        self.scene.remove(self.scene.with_riders(self.sel))
        self.sel.clear()
        self.commit()
        self.changed()

    def clear_all(self):
        """Empty this canvas, as one undo step."""
        self.set_tool(self.tool)     # settles a text or line that isn't finished
        self.scene.remove(list(self.scene.els))
        self.sel.clear()
        self.commit()
        self.changed()

    def reorder(self, where):
        self.scene.reorder(self.scene.with_riders(self.sel), where)
        self.commit()
        self.changed()

    def duplicate(self):
        self._add_copies(self.scene.copies(self.scene.with_riders(self.sel), 16, 16))

    def _add_copies(self, els):
        if self.tool != "select":
            self.set_tool("select")
        self.scene.put(*els)
        self.sel = {e.id for e in els}
        self.commit()
        self.changed()

    def toggle_group(self, group=None):
        if group is None:
            groups = {self.scene.els[i].group for i in self.sel}
            group = len(groups) > 1 or groups == {None}
        name = sk.new_id() if group and len(self.sel) > 1 else None
        self.scene.put(*(self.scene.els[i].but(group=name) for i in self.sel))
        self.commit()
        self.changed()

    def nudge(self, dx, dy):
        ids = self.scene.with_riders(self.sel)
        self.scene.put(*(self.scene.els[i].moved(dx, dy) for i in ids))
        self.commit()
        self.changed()

    def step(self, back):
        self.finish_edit()
        if self.scene.step(back):
            self.sel &= self.scene.els.keys()
            self.app.save_soon()
        self.changed()

    # --- clipboard --------------------------------------------------------

    def clipboard(self):
        return Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)

    def copy(self):
        if self.sel:
            ids = self.scene.with_riders(self.sel)
            data = {"type": CLIP, "elements": [sk.dump(e) for i, e in self.scene.els.items()
                                               if i in ids]}
            self.clipboard().set_text(json.dumps(data, ensure_ascii=False), -1)

    def paste(self):
        self.clipboard().request_targets(lambda _c, targets, *_: self._later(
            self._paste_from, {t.name() for t in targets or ()}))

    @staticmethod
    def _later(ask, *args):
        """Ask the clipboard the next question, but not from within the last answer: GTK
        cleans that up afterwards, and the owner of a big picture takes it for a sign to
        go on sending."""
        GLib.idle_add(lambda: ask(*args) and False)

    def can_paste(self):
        # the clipboard answers later: the board may be busy or closed by then
        return self.app.board is self and not self.editing and not self.act

    def _paste_from(self, kinds):
        """Pick what to paste from the kinds of data on the clipboard."""
        if "text/uri-list" in kinds:
            self.clipboard().request_uris(
                lambda _c, uris: self._pasted_files(uris) or self._later(self._paste_picture, kinds))
        else:
            self._paste_picture(kinds)

    def _paste_picture(self, kinds):
        def text(use):
            self.clipboard().request_text(lambda _c, t: use(t))
        if not any(k.startswith("image/") for k in kinds):
            text(self._pasted)
        elif kinds & {"UTF8_STRING", "text/plain", "text/plain;charset=utf-8", "STRING"}:
            # spreadsheets add a picture of the text, browsers add the address of a picture
            text(lambda t: self._later(self._request_picture, kinds) if not t or re.fullmatch(
                r"\s*(https?|file|data|blob):\S+\s*", t) else self._pasted(t))
        else:
            self._request_picture(kinds)

    def _request_picture(self, kinds):
        kind = next((k for k in PICTURES if k in kinds), None)
        if kind:        # the file as it is
            def came(_c, data):      # get_data crashes if there is none
                self._pasted_pictures([picturelib.add(data.get_data())
                                       if data.get_length() > 0 else None])
            self.clipboard().request_contents(Gdk.Atom.intern(kind, False), came)
        else:
            def got(_c, pixbuf):
                ok, data = pixbuf.save_to_bufferv("png", [], []) if pixbuf else (False, None)
                self._pasted_pictures([picturelib.add(data) if ok else None])
            self.clipboard().request_image(got)

    def _pasted_files(self, uris):
        """Files copied in a file manager. False if there is no picture among them."""
        paths = [Gio.File.new_for_uri(u).get_path() for u in uris or ()]
        found = [p for p in (picturelib.add_file(p) for p in paths[:50] if p) if p]
        if found:
            self._pasted_pictures(found)
        return bool(found)

    def _pasted_pictures(self, found):
        """found: name, width and height of each picture, None if it can't be read."""
        if not self.can_paste():
            return
        if None in found:
            self.hint.set_text("This picture can't be read")
            return
        x, y = self.to_board(*self.pointer)
        w, h = self.size()
        area = (*self.to_board(w * 0.04, h * 0.1), *self.to_board(w * 0.96, h * 0.92))
        most = ((area[2] - area[0]) * 0.65, (area[3] - area[1]) * 0.65)
        note = self.element_at(x, y, lambda e: e.type == "note")
        if note:         # small enough to lie on the note, so it stays with it
            _, top, _, text = sk.label_box(note)
            top += text + 4 if note.text.strip() else 0
            foot = note.y + note.h - 8 - (sk.PREVIEW if note.inside else 0)
            if foot - top < 50:
                top = note.y + sk.HEADER + 4
            area = (note.x + 8, top, note.x + note.w - 8, max(foot, top + 50))
            most = (area[2] - area[0], area[3] - area[1])
        new = []
        for i, (name, pw, ph) in enumerate(found):
            k = min(1, most[0] / pw, most[1] / ph)
            w, h, step = max(pw * k, 1), max(ph * k, 1), i * 24 / self.zoom
            # around the pointer, but in view
            left = max(area[0], min(x - w / 2 + step, area[2] - w))
            top = max(area[1], min(y - h / 2 + step, area[3] - h))
            new.append(sk.make("image", image=name, x=float(round(left)), y=float(round(top)),
                               w=float(w), h=float(h), round=False))
        self._add_copies(new)

    def _pasted(self, text):
        if not text or not self.can_paste():
            return
        x, y = self.to_board(*self.pointer)
        try:
            data = json.loads(text)
            if data["type"] != CLIP or not data["elements"]:
                raise ValueError("something else")
            els = [sk.clean(d) for d in data["elements"]]
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
            self._add_copies([sk.fitted(sk.make(
                "text", x=x, y=y, text=text.strip()[:20000], size=self.style["size"],
                stroke=self.style["stroke"]))])
            return
        x0, y0, x1, y1 = sk.bounds_all(els)
        self._add_copies(self.scene.renamed(els, x - (x0 + x1) / 2, y - (y0 + y1) / 2))

    def picture(self, ids=None, scale=2):
        """The drawing, or a part of it, as a cairo surface."""
        els = [e for i, e in self.scene.els.items() if not ids or i in ids]
        if not els:
            return None
        x0, y0, x1, y1 = sk.bounds_all(els)
        w, h = x1 - x0 + 48, y1 - y0 + 48
        scale = min(scale, 8000 / max(w, h))
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, math.ceil(w * scale), math.ceil(h * scale))
        cr = cairo.Context(surface)
        cr.set_source_rgb(*sk.rgb(self.colors["bg"]))
        cr.paint()
        cr.scale(scale, scale)
        cr.translate(24 - x0, 24 - y0)
        paper = self.scene.on_paper()
        for e in els:
            sk.draw(cr, e, self.papers, e.id in paper)
        return surface

    def copy_picture(self):
        self.finish_edit()
        surface = self.picture(self.scene.with_riders(self.sel))
        if surface:
            self.clipboard().set_image(Gdk.pixbuf_get_from_surface(
                surface, 0, 0, surface.get_width(), surface.get_height()))
            self.hint.set_text("Copied as a picture")

    # --- keys -------------------------------------------------------------

    def _on_key(self, _w, ev):
        key = plain_key(self, ev)
        ctrl, shift, alt = (bool(ev.state & m) for m in (CTRL, SHIFT, ALT))
        if self.editing:
            if ev.keyval == Gdk.KEY_Escape or (ctrl and ev.keyval == Gdk.KEY_Return):
                self.finish_edit()
            elif ctrl and key == Gdk.KEY_z:
                self.history.step(not shift)
            else:
                return False
            return True
        name = Gdk.keyval_name(key) or ""
        if self.act and self.act["kind"] != "chain":
            return True          # not in the middle of a drag
        if name == "Escape":
            self._escape()
        elif ctrl:
            self._ctrl_key(name, shift)
        elif alt:
            if shift and name == "c":
                self.copy_picture()
        elif self.act:
            if name in ("Return", "KP_Enter"):
                self.finish_line()
        elif name == "space":
            self.space = True
            self.set_cursor("grab")
        elif name in ("Delete", "BackSpace"):
            self.delete()
        elif name in ("Return", "KP_Enter"):
            if len(self.sel) == 1 and self.scene.els[next(iter(self.sel))].type not in ("pen", "image"):
                self.write(next(iter(self.sel)))
        elif name in ("Left", "Right", "Up", "Down"):
            d = 10 if shift else 1
            self.nudge(*{"Left": (-d, 0), "Right": (d, 0), "Up": (0, -d), "Down": (0, d)}[name])
        elif shift and name == "1":
            self.show_all_content()
        elif shift and name == "slash":
            self.toggle_help()
        elif not shift:
            if name == "q":
                self.toggle_lock()
            elif name == "b":
                self.toggle_clear()
            else:
                for tool, letter, number, *_ in TOOLS:
                    if name in (letter, number) and name:
                        self.set_tool(tool)
        return True

    def _on_key_up(self, _w, ev):
        if self.space and ev.keyval == Gdk.KEY_space:
            self.space = False
            if not self.act:
                self.set_cursor(CURSORS.get(self.tool, "crosshair"))
        return False

    def _escape(self):
        if self.act:
            self.finish_line()
        elif self.help.get_visible():
            self.help.hide()
        elif self.tool != "select":
            self.set_tool("select")
        elif self.sel:
            self.sel.clear()
            self.changed()
        elif time.monotonic() - self.escaped < 2:
            self.app.back()
        else:       # one Esc too many is easily pressed
            self.escaped = time.monotonic()
            self.hint.set_text("Esc again to go back" if self.app.path else "Esc again to close the board")

    def _ctrl_key(self, name, shift):
        if name == "z":
            self.step(not shift)
        elif name == "y":
            self.step(False)
        elif name == "a":
            self.set_tool("select")
            self.sel = set(self.scene.els)
            self.changed()
        elif name == "c":
            self.copy()
        elif name == "x":
            self.copy()
            self.delete()
        elif name == "v":
            self.paste()
        elif name == "d":
            self.duplicate()
        elif name in ("Delete", "BackSpace"):
            self.clear_all()
        elif name == "g":
            self.toggle_group(not shift)
        elif name == "bracketleft":
            self.reorder("back" if shift else "down")
        elif name == "bracketright":
            self.reorder("front" if shift else "up")
        elif name == "0":
            self.go_home()
        elif name in ("equal", "plus", "KP_Add"):
            self.zoom_by(1.2)
        elif name in ("minus", "KP_Subtract"):
            self.zoom_by(1 / 1.2)

    def finish(self):
        """Settle everything before the board closes."""
        self.finish_edit()
        if self.act:
            if self.act["kind"] == "chain":
                self.finish_line()
            elif self.act["kind"] == "draw":
                self.scene.remove([self.act["id"]])
            self.act = None
        self.scene.relink()

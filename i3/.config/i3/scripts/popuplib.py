"""Shared base for the bar popups (calendar-popup, world-clock, docker-popup,
mic-popup, updates-popup, calcifer-popup, memory-popup, weather-popup):
pywal colors, common styling, placement above the bar, and closing behavior."""
import datetime as dt
import fcntl
import json
import os
import signal
import subprocess
import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

# Wayland (sway) has no way to place a window or to catch clicks outside it, so there
# the popups and notes are drawn on transparent layers that cover the screen
WAYLAND = "Wayland" in type(Gdk.Display.get_default()).__name__
if WAYLAND:
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell

BAR_SPACE = 44   # polybar height + offset + a small gap
EDGE = 8         # same side margin as polybar

FALLBACK = {"bg": "#101c25", "fg": "#c3c6c8", "muted": "#5f6b74",
            "primary": "#70D1A2", "accent": "#ADCF90"}

CSS = """
* {{ font-family: "JetBrainsMono Nerd Font"; color: {fg}; }}
window {{ background-color: {bg}; }}
#root {{ padding: 16px 18px 14px 18px; }}
#clock {{ font-size: 32px; font-weight: 800; color: {primary}; }}
#today {{ font-size: 12px; color: {fg}; }}
#rule {{ background-color: alpha({muted}, 0.35); min-height: 1px; margin: 12px 0 8px 0; }}
button {{ background: none; border: none; box-shadow: none; text-shadow: none;
          outline: none; padding: 4px 10px; min-height: 0; min-width: 0;
          border-radius: 8px; transition: background-color 120ms; }}
button:hover {{ background-color: alpha({primary}, 0.18); }}
window.layer {{ background-color: transparent; }}
.layer #root {{ background-color: {bg}; border-radius: 12px; }}
#title label {{ font-size: 14px; font-weight: 700; }}
.nav label {{ font-size: 16px; color: {accent}; }}
"""


def single_instance(name):
    """Return a held lock, or close the popup that is already open and exit."""
    path = os.path.join(GLib.get_user_runtime_dir(), f"{name}.lock")
    lock = open(path, "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.seek(0)
        pid = lock.read().strip()
        if pid.isdigit():
            os.kill(int(pid), signal.SIGTERM)
        sys.exit(0)
    lock.truncate(0)
    lock.write(str(os.getpid()))
    lock.flush()
    return lock


def palette():
    try:
        with open(os.path.expanduser("~/.cache/wal/colors.json")) as f:
            wal = json.load(f)
        c = wal["colors"]
        return {"bg": wal["special"]["background"], "fg": wal["special"]["foreground"],
                "muted": c["color8"], "primary": c["color4"], "accent": c["color6"]}
    except (OSError, ValueError, KeyError):
        return FALLBACK


def layer_window(win, name, fill=True):
    """Make win a Wayland layer above everything, covering the screen if fill."""
    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_namespace(win, name)
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.OVERLAY)
    if fill:
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(win, edge, True)
        GtkLayerShell.set_exclusive_zone(win, -1)  # also over the bar
    win.set_visual(win.get_screen().get_rgba_visual())
    win.get_style_context().add_class("layer")


def ask_pointer():
    """sway reports the pointer only when it moves: move it by nothing. For timeouts."""
    subprocess.Popen(["swaymsg", "-q", "seat - cursor move 0 0"])
    return False


def label(text="", name=None, *classes):
    w = Gtk.Label(label=text)
    if name:
        w.set_name(name)
    for c in classes:
        w.get_style_context().add_class(c)
    return w


def button(text, action, *classes):
    b = Gtk.Button(label=text, can_focus=False)
    for c in classes:
        b.get_style_context().add_class(c)
    b.connect("clicked", lambda *_: action())
    return b


class Popup(Gtk.Window):
    """Clock and date on top; subclasses add content to self.root, then call
    open(). They override on_tick, on_key_name and on_scroll_step."""

    def __init__(self, name):
        # POPUP bypasses i3, so focus-follows-mouse can't dismiss it
        super().__init__(type=Gtk.WindowType.TOPLEVEL if WAYLAND else Gtk.WindowType.POPUP)
        self.set_wmclass(name, name.capitalize())
        self.scroll = 0.0
        self.grab_tries = 0

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.root.set_name("root")
        self.add(self.root)
        self.clock = label("", "clock")
        self.date = label("", "today")
        rule = Gtk.Box()
        rule.set_name("rule")
        for w in (self.clock, self.date, rule):
            self.root.pack_start(w, False, False, 0)

        self.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK
                        | Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("key-press-event", self._on_key)
        self.connect("scroll-event", self._on_scroll)
        self.connect("button-press-event", self._on_click)
        self.connect("destroy", Gtk.main_quit)

        if WAYLAND:
            layer_window(self, name)
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)
            self.root.set_halign(Gtk.Align.START)
            self.root.set_valign(Gtk.Align.END)
            self.root.set_margin_bottom(BAR_SPACE)
            self.root.set_opacity(0)  # until the pointer position is known
            self.anchor = None
            self.connect("enter-notify-event", self._on_enter)
            return
        display = Gdk.Display.get_default()
        _, self.anchor, y = display.get_default_seat().get_pointer().get_position()
        self.area = display.get_monitor_at_point(self.anchor, y).get_geometry()

    def on_tick(self, now):
        pass

    def on_key_name(self, key, char):
        pass

    def on_scroll_step(self, step):
        pass

    def open(self):
        self._tick()
        self.root.show_all()
        self.place()
        self.show()
        GLib.timeout_add_seconds(1, self._tick)
        if WAYLAND:
            GLib.timeout_add(40, ask_pointer)
            GLib.timeout_add(250, self._on_enter)
        else:
            self._grab()

    def _on_enter(self, _w=None, ev=None):
        """Wayland tells the pointer position only once it is over the window."""
        if self.anchor is None:
            self.anchor = int(ev.x_root) if ev else self.get_allocated_width() * 3 // 4
            self.place()
            self.root.set_opacity(1)
        return False

    def place(self):
        """Above the bar, centered on where it was opened, kept on screen."""
        if WAYLAND:
            if self.anchor is not None:
                width = self.root.get_preferred_size()[1].width - self.root.get_margin_start()
                self.root.set_margin_start(max(EDGE, min(
                    self.anchor - width // 2, self.get_allocated_width() - width - EDGE)))
            return
        size = self.get_preferred_size()[1]
        a = self.area
        left = min(max(self.anchor - size.width // 2, a.x + EDGE),
                   a.x + a.width - size.width - EDGE)
        self.resize(size.width, size.height)
        self.move(left, a.y + a.height - BAR_SPACE - size.height)

    def _grab(self):
        """Take input so keys and outside clicks reach us. The bar holds the
        pointer until the mouse button is released, so retry briefly."""
        status = Gdk.Display.get_default().get_default_seat().grab(
            self.get_window(), Gdk.SeatCapabilities.ALL, True, None, None, None)
        if status != Gdk.GrabStatus.SUCCESS:
            self.grab_tries += 1
            if self.grab_tries < 100:
                GLib.timeout_add(30, self._grab)
            else:
                self.destroy()
        return False

    def _tick(self):
        now = dt.datetime.now()
        self.clock.set_text(now.strftime("%H:%M"))
        self.date.set_text(f"{now:%A}, {now.day} {now:%B}")
        self.on_tick(now)
        return True

    def _on_key(self, _w, ev):
        # read keys through the first layout (us), so they work in Hebrew too
        keymap = Gdk.Keymap.get_for_display(Gdk.Display.get_default())
        ok, keyval, *_ = keymap.translate_keyboard_state(
            ev.hardware_keycode, ev.state, 0)
        if not ok:
            keyval = ev.keyval
        code = Gdk.keyval_to_unicode(keyval)
        ctrl = ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK)
        char = chr(code) if code >= 32 and code != 127 and not ctrl else ""
        self.on_key_name(Gdk.keyval_name(keyval), char)
        return True

    def _on_scroll(self, _w, ev):
        if ev.direction == Gdk.ScrollDirection.SMOOTH:
            self.scroll += ev.delta_y
        else:
            self.scroll += {Gdk.ScrollDirection.UP: -1,
                            Gdk.ScrollDirection.DOWN: 1}.get(ev.direction, 0)
        if abs(self.scroll) >= 1:
            step = 1 if self.scroll > 0 else -1
            self.scroll = 0.0
            self.on_scroll_step(step)
        return True

    def _on_click(self, _w, ev):
        if WAYLAND:
            r = self.root.get_allocation()
            x, y, w, h = r.x, r.y, r.width, r.height
        else:
            x, y = self.get_position()
            w, h = self.get_size()
        if not (x <= ev.x_root < x + w and y <= ev.y_root < y + h):
            self.destroy()
        return True


def run(name, popup, css=""):
    """Show popup() as the only instance; a second run closes it instead."""
    lock = single_instance(name)  # noqa: F841 (held until exit)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    provider = Gtk.CssProvider()
    provider.load_from_data((CSS + css).format(**palette()).encode())
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    popup().open()
    Gtk.main()

# dotfiles

Arch desktop themed from the wallpaper with pywal, in two versions with the same keys and look:

- **X11** (default): i3, polybar, picom
- **Wayland**: sway, waybar

Both share rofi, dunst, kitty, yazi, zsh, the bar popups and the sticky notes.

## Install

On a clean Arch install (for example from `archinstall` with the *minimal* profile),
log in as a normal user with sudo rights:

```bash
sudo pacman -S --needed git
git clone https://github.com/davidbz/dotfiles.git ~/dotfiles   # must be ~/dotfiles
~/dotfiles/install.sh             # X11 desktop, then reboot
~/dotfiles/install.sh --wayland   # Wayland desktop instead
~/dotfiles/install.sh --both      # both, choose on the login screen
# add --links-only to only (re)create the symlinks
```

It installs the packages, sets up the login screen (LightDM), services, zsh and the
symlinks. Not included, because they depend on the machine:

- CPU microcode and extra GPU drivers (`amd-ucode`, `vulkan-radeon`, ...)
- the wallpaper: until you run `set-wallpaper <image>`, a generated one is used
- the login screen picture: `/usr/share/backgrounds/login-wallpaper.jpg`
- the monitor layout: save yours with `autorandr --save arandrconfig` (X11), or put
  `output` lines in `~/.config/sway/local.conf` (Wayland)
- the place for the weather in the bar: put its `latitude longitude` in
  `~/.config/weather-location`; without it, no weather is shown

Each top-level folder is a [GNU Stow](https://www.gnu.org/software/stow/) package that
mirrors `$HOME`. For example, `i3/.config/i3` becomes `~/.config/i3`. Edit files
in place: `~/.config/...` *is* the repo. If a real file is in the way, `install.sh` moves it to `*.orig`.

| Package   | Links to                     |
|-----------|------------------------------|
| `i3`      | `~/.config/i3` (config; the scripts are used by sway too) |
| `sway`    | `~/.config/sway` (Wayland) |
| `waybar`  | `~/.config/waybar` (Wayland) |
| `picom`   | `~/.config/picom`            |
| `polybar` | `~/.config/polybar`          |
| `rofi`    | `~/.config/rofi`             |
| `dunst`   | `~/.config/dunst`            |
| `kitty`   | `~/.config/kitty`            |
| `yazi`    | `~/.config/yazi` (file manager) |
| `wal`     | `~/.config/wal` (pywal templates) |
| `gtk`     | `~/.config/gtk-3.0/settings.ini`, `~/.Xresources` (theme, icons, cursor) |
| `autostart` | `~/.config/autostart` (stops duplicate autostarts) |
| `zsh`     | `~/.zshrc`                   |
| `bin`     | `~/.local/bin/set-wallpaper` |

`system/` holds the LightDM config; `install.sh` copies it to `/etc`.
Package lists: `packages/{common,x11,wayland}.txt`, and `*-aur.txt` for the AUR.

## Sticky notes and the board

Click the note icon in the bar for a sticky note. `$mod+b` (or a middle click on the
icon) opens the board: a see-through sheet over the desktop to
draw on, with the tools and shortcuts of [Excalidraw](https://excalidraw.com). Press `?`
there for the list.

- Notes are the same on the desktop and on the board. What you draw on a note stays on it
  and moves along; arrows stay attached to notes and shapes.
- Each note also has a canvas of its own, saved in the note. The pencil on the note opens
  it, and the note then shows a small picture of it; click that to open it again.
- `Ctrl+V` pastes pictures: a screenshot, an image from the browser, or picture files copied
  in a file manager. Pasted over a note, a picture is made to fit on it.
- The board has no edges. Notes outside the desktop's part of it show only on the board,
  as do drawings that are not on a note.
- `B` clears the frosted background, to draw on or point at (laser, `K`) what is on screen.

Everything is saved in `~/.local/share/sticky-notes`: `notes.json`, and the pasted pictures
in `images`. Pictures that are no longer used go to the trash at the next start.

## Theming

`set-wallpaper <image>` sets the wallpaper and recolors everything from it.
`~/.config/i3/scripts/rice-start` (run by i3 at login and restart) starts
the wallpaper, picom, polybar and `picom-vt-watch`. That watcher restarts
picom when you switch back from another VT (Ctrl+Alt+F7), because its glx
backend can freeze on amdgpu after a VT switch.

On Wayland, `~/.config/sway/scripts/sway-start` does the same for sway and waybar.
Plain sway has no blur or rounded corners. For those, replace it with
[SwayFX](https://github.com/WillPower3309/swayfx): `yay -S swayfx`. It uses the same
config, and `sway-start` turns the effects on.

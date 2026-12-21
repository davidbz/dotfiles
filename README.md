# dotfiles

Arch + i3, themed from the wallpaper with pywal: picom, polybar, rofi, dunst, kitty, zsh.

## Install

```bash
git clone git@github.com:davidbz/dotfiles.git ~/dotfiles
~/dotfiles/install.sh               # packages + oh-my-zsh + symlinks
~/dotfiles/install.sh --links-only  # just the symlinks
```

Each top-level folder is a [GNU Stow](https://www.gnu.org/software/stow/) package that
mirrors `$HOME`. For example, `i3/.config/i3` becomes `~/.config/i3`. Edit files
in place: `~/.config/...` *is* the repo. If a real file is in the way, `install.sh` moves it to `*.orig`.

| Package   | Links to                     |
|-----------|------------------------------|
| `i3`      | `~/.config/i3` (config + status/popup scripts) |
| `picom`   | `~/.config/picom`            |
| `polybar` | `~/.config/polybar`          |
| `rofi`    | `~/.config/rofi`             |
| `dunst`   | `~/.config/dunst`            |
| `kitty`   | `~/.config/kitty`            |
| `wal`     | `~/.config/wal` (pywal templates) |
| `zsh`     | `~/.zshrc`                   |
| `bin`     | `~/.local/bin/set-wallpaper` |

Package lists: `packages/pacman.txt`, `packages/aur.txt`.

## Theming

`set-wallpaper <image>` sets the wallpaper and recolors everything from it.
`~/.config/i3/scripts/rice-start` (run by i3 at login and restart) starts
the wallpaper, picom, polybar and `picom-vt-watch`. That watcher restarts
picom when you switch back from another VT (Ctrl+Alt+F7), because its glx
backend can freeze on amdgpu after a VT switch.

#!/usr/bin/env bash
# Bootstrap for a clean Arch install: packages, oh-my-zsh, login screen and services,
# then symlink every package into ~ with GNU Stow.
#   ./install.sh                X11 desktop: i3, polybar, picom (same as --x11)
#   ./install.sh --wayland      Wayland desktop: sway, waybar
#   ./install.sh --both         both; choose one on the login screen
#   add --links-only            only (re)create the symlinks
set -euo pipefail

DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)

usage() { sed -n '2,/^set /{/^#/s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"; exit "${1:-0}"; }

STACKS=() LINKS_ONLY=
for arg; do
  case $arg in
    --x11) STACKS+=(x11) ;;
    --wayland) STACKS+=(wayland) ;;
    --both) STACKS=(x11 wayland) ;;
    --links-only) LINKS_ONLY=1 ;;
    -h | --help) usage ;;
    *) echo "unknown option: $arg" >&2; usage 1 >&2 ;;
  esac
done
((${#STACKS[@]})) || STACKS=(x11)

has() { [[ " ${STACKS[*]} " == *" $1 "* ]]; }

# i3 is always linked: its scripts folder is shared by both desktops
PACKAGES=(i3 rofi dunst kitty yazi wal gtk zsh bin)
has x11 && PACKAGES+=(picom polybar autostart)
has wayland && PACKAGES+=(sway waybar)

[[ $EUID -ne 0 ]] || { echo "Run as your user, not root." >&2; exit 1; }

# list "" -> official packages, list -aur -> AUR packages, for the chosen desktops
list() {
  local part
  for part in common "${STACKS[@]}"; do
    [[ ! -f $DIR/packages/$part$1.txt ]] || grep -Ev '^\s*(#|$)' "$DIR/packages/$part$1.txt"
  done
}

install_packages() {
  echo ":: pacman packages"
  # as arguments: reading the list from a pipe only works with a terminal
  # shellcheck disable=SC2046
  sudo pacman -Syu --needed --noconfirm $(list "")

  if ! command -v yay >/dev/null; then
    echo ":: building yay"
    tmp=$(mktemp -d)
    git clone --depth 1 https://aur.archlinux.org/yay-bin.git "$tmp/yay"
    (cd "$tmp/yay" && makepkg -si --noconfirm)
    rm -rf "$tmp"
  fi
  echo ":: AUR packages"
  # shellcheck disable=SC2046
  yay -S --needed --noconfirm $(list -aur)

  if [[ ! -d /usr/share/themes/Arc-Darker ]]; then
    echo ":: building the Arc GTK theme"
    tmp=$(mktemp -d)
    cp "$DIR/packages/arc-gtk-theme/PKGBUILD" "$tmp/"
    (cd "$tmp" && makepkg -si --noconfirm)
    rm -rf "$tmp"
  fi

  if [[ ! -d ~/.oh-my-zsh ]]; then
    echo ":: oh-my-zsh"
    git clone --depth 1 https://github.com/ohmyzsh/ohmyzsh.git ~/.oh-my-zsh
  fi
  local tab=~/.oh-my-zsh/custom/plugins/fzf-tab
  [[ -d $tab ]] || git clone --depth 1 https://github.com/Aloxaf/fzf-tab "$tab"
}

setup_system() {
  echo ":: login screen and services"
  local session=i3
  has x11 || session=sway
  # the session preselected on the login screen
  sed "s/^user-session=.*/user-session=$session/" "$DIR/system/lightdm/lightdm.conf.d/50-dotfiles.conf" |
    sudo install -Dm644 /dev/stdin /etc/lightdm/lightdm.conf.d/50-dotfiles.conf
  [[ -e /etc/lightdm/slick-greeter.conf ]] ||
    sudo install -Dm644 "$DIR/system/lightdm/slick-greeter.conf" /etc/lightdm/slick-greeter.conf
  sudo systemctl enable lightdm NetworkManager power-profiles-daemon docker.socket
  sudo usermod -aG docker "$USER"   # for the docker count in the bar; equals root access
  [[ $(getent passwd "$USER" | cut -d: -f7) == */zsh ]] || sudo chsh -s /usr/bin/zsh "$USER"
}

link() {
  echo ":: linking ${PACKAGES[*]}"
  # Other programs write here too: make real folders, so stow links only our files
  mkdir -p ~/.config/{gtk-3.0,autostart} ~/.local/bin
  # Stow refuses to overwrite real files; move those aside first.
  # (conflict message formats: stow 2.3, then 2.4)
  local conflicts
  conflicts=$(stow -d "$DIR" -t ~ -n -R "${PACKAGES[@]}" 2>&1 |
    sed -nE 's/.*existing target is [^:]*: (.+)$/\1/p
             s/.*over existing target ([^ ]+) since.*/\1/p') || true
  for c in $conflicts; do
    echo "   moving ~/$c -> ~/$c.orig"
    mv ~/"$c" ~/"$c.orig"
  done
  stow -d "$DIR" -t ~ -R "${PACKAGES[@]}"
}

if [[ $LINKS_ONLY ]]; then
  link
  echo ":: done (\$mod+Shift+r restarts i3 / reloads sway)"
else
  install_packages
  setup_system
  link
  echo ":: building the Calcifer font for the bar"
  ~/.config/i3/scripts/calcifer-font
  echo ":: handwriting fonts for the sticky notes"
  ~/.config/i3/scripts/note-fonts
  echo ":: done, now reboot. Then pick a wallpaper: set-wallpaper <image>"
fi

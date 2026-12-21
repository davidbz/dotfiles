#!/usr/bin/env bash
# Bootstrap: install packages, oh-my-zsh, then symlink every package into ~ with GNU Stow.
#   ./install.sh               everything
#   ./install.sh --links-only  only (re)create the symlinks
set -euo pipefail

DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PACKAGES=(i3 picom polybar rofi dunst kitty wal zsh bin)

[[ $EUID -ne 0 ]] || { echo "Run as your user, not root." >&2; exit 1; }

list() { grep -Ev '^\s*(#|$)' "$DIR/packages/$1"; }

install_packages() {
  echo ":: pacman packages"
  list pacman.txt | sudo pacman -S --needed --noconfirm -

  if ! command -v yay >/dev/null; then
    echo ":: building yay"
    tmp=$(mktemp -d)
    git clone --depth 1 https://aur.archlinux.org/yay-bin.git "$tmp/yay"
    (cd "$tmp/yay" && makepkg -si --noconfirm)
    rm -rf "$tmp"
  fi
  echo ":: AUR packages"
  list aur.txt | yay -S --needed --noconfirm -

  if [[ ! -d ~/.oh-my-zsh ]]; then
    echo ":: oh-my-zsh"
    git clone --depth 1 https://github.com/ohmyzsh/ohmyzsh.git ~/.oh-my-zsh
  fi
  local tab=~/.oh-my-zsh/custom/plugins/fzf-tab
  [[ -d $tab ]] || git clone --depth 1 https://github.com/Aloxaf/fzf-tab "$tab"
}

link() {
  echo ":: linking ${PACKAGES[*]}"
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

[[ ${1:-} == --links-only ]] || install_packages
link
echo ":: done (log out and back in, or \$mod+Shift+r to restart i3)"

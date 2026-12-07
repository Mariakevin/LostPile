#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
SYSTEMD_USER_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

python3 -m pip install --user --no-build-isolation --no-deps --break-system-packages "$ROOT"

install -Dm644 "$ROOT/data/io.github.lostpile.LostPile.desktop" \
  "$DATA_HOME/applications/io.github.lostpile.LostPile.desktop"
install -Dm644 "$ROOT/data/io.github.lostpile.LostPile.svg" \
  "$DATA_HOME/icons/hicolor/scalable/apps/io.github.lostpile.LostPile.svg"
install -Dm644 "$ROOT/data/io.github.lostpile.LostPile.metainfo.xml" \
  "$DATA_HOME/metainfo/io.github.lostpile.LostPile.metainfo.xml"
install -Dm644 "$ROOT/data/lost-pile.service" \
  "$SYSTEMD_USER_DIR/lost-pile.service"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DATA_HOME/applications" || true
fi

echo "LostPile 1.0.0 installed to $HOME/.local."
echo "Run 'lost-pile' or 'systemctl --user enable --now lost-pile.service'."

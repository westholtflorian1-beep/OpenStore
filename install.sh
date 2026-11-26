#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "$0")" && pwd)"
if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3 is required." >&2
    exit 1
fi
python3 -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/python" -m pip install -r "$ROOT/requirements.txt"
chmod +x "$ROOT/run.sh"
APP_DIR="$HOME/.local/share/applications"
mkdir -p "$APP_DIR"
cat > "$APP_DIR/openstore.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=OpenStore
Comment=Discover and manage Linux applications
Exec=$ROOT/run.sh
Icon=system-software-install
Terminal=false
Categories=System;PackageManager;
StartupNotify=true
EOF
chmod 644 "$APP_DIR/openstore.desktop"
echo "OpenStore installed for this user."
echo "Launch it from your application menu or run: $ROOT/run.sh"

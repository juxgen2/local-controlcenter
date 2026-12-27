#!/bin/bash
# Installe Studio Control comme LaunchAgent macOS (démarrage à l'ouverture de session).
# Utilisation : ./install_launchagent.sh [install|uninstall]
set -euo pipefail
cd "$(dirname "$0")"
REPO="$(pwd)"
LABEL="com.studio-control"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
UV="$(command -v uv || echo "$HOME/.local/bin/uv")"

case "${1:-install}" in
  uninstall)
    launchctl unload "$PLIST" 2>/dev/null || true
    rm -f "$PLIST"
    echo "LaunchAgent $LABEL désinstallé."
    ;;
  install)
    mkdir -p "$HOME/Library/LaunchAgents" data
    cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>$UV</string>
        <string>--directory</string>
        <string>$REPO</string>
        <string>run</string>
        <string>python</string>
        <string>-m</string>
        <string>studio_control</string>
    </array>
    <key>WorkingDirectory</key><string>$REPO</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>STUDIO_CONTROL_PORT</key><string>8765</string>
        <key>STUDIO_CONTROL_HOST</key><string>127.0.0.1</string>
    </dict>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><false/>
    <key>StandardOutPath</key><string>$REPO/data/studio-control.log</string>
    <key>StandardErrorPath</key><string>$REPO/data/studio-control.log</string>
</dict>
</plist>
PLIST_EOF
    launchctl unload "$PLIST" 2>/dev/null || true
    launchctl load "$PLIST"
    echo "LaunchAgent $LABEL installé et chargé → http://127.0.0.1:8765"
    echo "Désinstallation : ./install_launchagent.sh uninstall"
    ;;
  *)
    echo "Usage : $0 [install|uninstall]" >&2; exit 1 ;;
esac
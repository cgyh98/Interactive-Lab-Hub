#!/bin/bash
# Start Dr. Simi automatically on the brain Pi, or undo it.
#
#   bash scripts/brain_boot.sh install      services + kiosk at login, starts them now
#   bash scripts/brain_boot.sh status
#   bash scripts/brain_boot.sh uninstall    removes everything this added, back to a normal desktop
#
# What it adds (nothing else on the Pi is changed):
#   /etc/systemd/system/drsimi-brain.service, drsimi-ui.service, drsimi-sim-hands.service
#   /etc/systemd/system/drsimi-eyes.service      (only if eyes/.venv exists: face recognition on this Pi too)
#   ~/.config/autostart/drsimi-kiosk.desktop     (opens ui/kiosk.sh when the desktop starts)
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
DRSIMI="$(dirname "$HERE")"
UNITS="drsimi-brain drsimi-ui drsimi-sim-hands"
[ -d "$DRSIMI/eyes/.venv" ] && UNITS="$UNITS drsimi-eyes"     # one Pi does brain + eyes
AUTOSTART="$HOME/.config/autostart/drsimi-kiosk.desktop"

case "$1" in
  install)
    # stop copies started by hand, so they don't fight the services
    pkill -f "brain/brain.py" || true
    pkill -f "ui/app.py" || true
    pkill -f "tools/sim_devices.py" || true
    pkill -f "eyes/eyes.py" || true
    for u in $UNITS; do sudo cp "$HERE/systemd/$u.service" /etc/systemd/system/; done
    sudo systemctl daemon-reload
    sudo systemctl enable --now $UNITS
    mkdir -p "$(dirname "$AUTOSTART")"
    cat > "$AUTOSTART" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Dr. Simi screen
Comment=Dr. Simi touchscreen in kiosk mode (remove with: bash $HERE/brain_boot.sh uninstall)
Exec=bash $DRSIMI/ui/kiosk.sh
X-GNOME-Autostart-enabled=true
DESKTOP
    bash "$DRSIMI/ui/kiosk.sh"
    echo "Installed. It all starts by itself after a reboot."
    ;;
  uninstall)
    bash "$DRSIMI/ui/kiosk.sh" stop || true
    rm -f "$AUTOSTART"
    sudo systemctl disable --now $UNITS drsimi-eyes 2>/dev/null || true
    for u in $UNITS drsimi-eyes; do sudo rm -f "/etc/systemd/system/$u.service"; done
    sudo systemctl daemon-reload
    echo "Removed. (Mosquitto stays installed: sudo systemctl disable --now mosquitto to stop it too.)"
    ;;
  status)
    for u in mosquitto $UNITS; do printf "%-18s %s\n" "$u" "$(systemctl is-active "$u" 2>/dev/null)"; done
    printf "%-18s %s\n" "kiosk at login" "$([ -f "$AUTOSTART" ] && echo yes || echo no)"
    printf "%-18s %s\n" "kiosk open" "$(pgrep -f -- "--user-data-dir=$HOME/.config/drsimi-kiosk" >/dev/null && echo yes || echo no)"
    ;;
  *)
    sed -n '2,12p' "$0"; exit 1 ;;
esac

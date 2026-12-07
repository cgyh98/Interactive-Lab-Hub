#!/bin/bash
# Show the Dr. Simi screen full screen on the brain Pi's display (Chromium kiosk mode).
#   ui/kiosk.sh          open it (re-opens if it's already up)
#   ui/kiosk.sh stop     close it, back to the desktop
# Uses its own Chromium profile, so the Pi's normal Chromium settings aren't touched.
PROFILE="$HOME/.config/drsimi-kiosk"
URL="${DRSIMI_UI_URL:-http://localhost:5000/?kiosk}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"

pkill -f -- "--user-data-dir=$PROFILE" && sleep 1
[ "$1" = "stop" ] && exit 0

# at boot the desktop can be up before the screen app: wait for it (up to 2 min)
for _ in $(seq 120); do
  curl -s -o /dev/null "${URL%%\?*}" && break
  sleep 1
done

nohup chromium --kiosk --noerrdialogs --disable-infobars --password-store=basic --ozone-platform=wayland \
  --user-data-dir="$PROFILE" --disable-features=Translate --overscroll-history-navigation=0 \
  --disable-pinch --check-for-update-interval=31536000 "$URL" > /tmp/drsimi-kiosk.log 2>&1 &
echo "kiosk open: $URL"

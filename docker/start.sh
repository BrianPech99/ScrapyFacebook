#!/bin/bash
set -eu
umask 077
trap 'exit 0' TERM INT
trap 'kill $(jobs -pr) 2>/dev/null || true; wait' EXIT
for ((account=1; account<=${FB_DESKTOPS:-1}; account++)); do
    display=:$((98 + account))
    rfb=$((5899 + account))
    port=$((7899 + account))
    key=/tmp/desktop-key-$account
    Xvfb "$display" -screen 0 1440x900x24 -nolisten tcp &
    for attempt in {1..100}; do
        if xdpyinfo -display "$display" >/dev/null 2>&1; then break; fi
        sleep 0.2
    done
    xdpyinfo -display "$display" >/dev/null
    DISPLAY="$display" openbox &
    python -c 'import secrets; print(secrets.token_hex(4))' > "$key"
    x11vnc -display "$display" -localhost -rfbport "$rfb" -forever -shared -passwdfile "$key" &
    websockify --web=/usr/share/novnc "$port" "127.0.0.1:$rfb" &
done
ln -sf /tmp/desktop-key-1 /tmp/desktop-key
python -m src.web &
wait -n
exit 1

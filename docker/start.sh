#!/bin/bash
set -eu
umask 077
trap 'exit 0' TERM INT
trap 'kill $(jobs -pr) 2>/dev/null || true; wait' EXIT
Xvfb "$DISPLAY" -screen 0 1440x900x24 -nolisten tcp &
for attempt in {1..50}; do
    if xdpyinfo >/dev/null 2>&1; then break; fi
    sleep 0.2
done
xdpyinfo >/dev/null
openbox &
python -c 'import secrets; print(secrets.token_hex(4))' > /tmp/desktop-key
x11vnc -display "$DISPLAY" -localhost -rfbport 5900 -forever -shared -passwdfile /tmp/desktop-key &
websockify --web=/usr/share/novnc 7900 127.0.0.1:5900 &
python -m src.web &
wait -n
exit 1

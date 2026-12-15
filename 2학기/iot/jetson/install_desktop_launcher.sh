#!/bin/sh
# Install the launcher for the existing Jetson voice viewer as the desktop user.
set -eu

root=$(realpath "${1:-$HOME/hearsal-audio-1129}")
desktop=$(xdg-user-dir DESKTOP)
applications="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
app_id=hearsal-jetson-audio.desktop
unit=hearsal-jetson-audio.service

test -x "$root/engines/bin/python"
test -f "$root/viewer.py"
test -f "$root/settings.json"
mkdir -p "$desktop" "$applications" "$units"

cat >"$units/$unit" <<EOF
[Unit]
Description=Hearsal Jetson audio display
PartOf=graphical-session.target
After=pipewire.service pipewire-pulse.service wireplumber.service
Wants=pipewire.service pipewire-pulse.service wireplumber.service

[Service]
WorkingDirectory=$root
ExecStartPre=-/usr/bin/amixer -q -c APE cset name='I2S2 Mux' ADMAIF1
ExecStartPre=-/usr/bin/amixer -q -c APE cset name='I2S2 Loopback' off
ExecStartPre=-/usr/bin/wpctl set-volume @DEFAULT_AUDIO_SINK@ 1.00
ExecStart="$root/engines/bin/python" "$root/viewer.py" --voice-config "$root/settings.json" --port 8767
KillSignal=SIGINT
EOF

cat >"$applications/$app_id" <<EOF
[Desktop Entry]
Type=Application
Name=히어설 음성 상담
Comment=윈도우 히어설 상담 서버에 연결합니다
Exec=/usr/bin/systemctl --user start --no-block $unit
Icon=audio-headset
Terminal=false
Categories=Education;
EOF

if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$applications/$app_id"
fi
install -m 0755 "$applications/$app_id" "$desktop/$app_id"
gio set "$desktop/$app_id" metadata::trusted true
systemctl --user daemon-reload

if [ "${2:-}" = --pin ]; then
    /usr/bin/python3 - "$app_id" <<'PY'
import sys
from gi.repository import Gio

shell = Gio.Settings.new("org.gnome.shell")
apps = shell.get_strv("favorite-apps")
if sys.argv[1] not in apps:
    if not shell.set_strv("favorite-apps", [*apps, sys.argv[1]]):
        raise SystemExit("Could not pin Hearsal to the dock")
    Gio.Settings.sync()
PY
fi

#!/usr/bin/env bash
# Turns a Raspberry Pi into GuildFM's kiosk. From power on it logs in to a session of its own
# that shows only GuildFM, full screen in Chromium, turned to portrait with touch turned to
# match. Outside GuildFM's playback hours the screen is off, and a tap wakes it for a few minutes
# (kiosk-screen.py). From power on until GuildFM shows, the screen shows GuildFM's logo and
# "Loading…" (kiosk-splash.png), upright. The normal desktop stays installed for when the Pi needs
# looking after.
#
# For Raspberry Pi OS with the desktop (trixie), logging in by itself as the user who runs this,
# with sudo. Copy it to the Pi with kiosk-screen.py and kiosk-splash.png, and run it there:
#
#   ./setup-kiosk.sh [address ...]
#
# The kiosk opens the first of the addresses that answers, and every minute looks again, moving
# when another has been first twice running. With none given they're https://guildfm.com, then
# the office machine by its address, http://10.240.1.61, which still answers when guildfm.com
# can't (the office's internet or Cloudflare is down). Not http://guildfm.local: GuildFM sends pages
# opened by name on to guildfm.com. Each address is a site of its own to the browser, so the kiosk
# has to be signed in on each.
#
# ROTATION=90 before the command turns the screen another way: 270 suits the office's screen and
# is the default, 90 is for a portrait screen that comes out upside down at 270, and 0 or 180 are
# landscape. Run it again to change either. `./setup-kiosk.sh desktop` goes back to the normal
# desktop, and running it without `desktop` comes back to the kiosk. Either way the change shows
# from the next start, or now with: sudo systemctl restart lightdm
set -euo pipefail

KIOSK=$HOME/.config/guildfm-kiosk
LIGHTDM=/etc/lightdm/lightdm.conf

login_to() { sudo sed -i "s/^#\?autologin-session=.*/autologin-session=$1/" "$LIGHTDM"; }

if [ "${1:-}" = desktop ]; then
	login_to rpd-labwc
	echo "The desktop comes back from the next start."
	exit
fi

URLS=$(for url in "$@"; do printf '%s ' "${url%/}"; done)
URLS=${URLS% }
URLS=${URLS:-https://guildfm.com http://10.240.1.61}
ROTATION=${ROTATION:-270}
# labwc turns the picture but not touch, which libinput turns with a calibration matrix.
case $ROTATION in
	0) TRANSFORM=normal MATRIX="1 0 0 0 1 0" ;;
	90) TRANSFORM=90 MATRIX="0 -1 1 1 0 0" ;;
	180) TRANSFORM=180 MATRIX="-1 0 1 0 -1 1" ;;
	270) TRANSFORM=270 MATRIX="0 1 0 -1 0 1" ;;
	*) echo "The rotation is 0, 90, 180 or 270."; exit 1 ;;
esac
command -v labwc-pi chromium kanshi > /dev/null || { echo "This needs Raspberry Pi OS with the desktop."; exit 1; }
SCREEN=$(dirname "$0")/kiosk-screen.py
SPLASH=$(dirname "$0")/kiosk-splash.png
for file in "$SCREEN" "$SPLASH"; do
	[ -f "$file" ] || { echo "Copy $(basename "$file") to the Pi too, next to this script."; exit 1; }
done
command -v wlopm > /dev/null || sudo apt-get install -y wlopm # switches the screen off and on
command -v swaybg > /dev/null || sudo apt-get install -y swaybg # the picture behind GuildFM

echo "== The kiosk's session, in $KIOSK"
mkdir -p "$KIOSK/labwc"

# Keeps DEBUG_PORT if it's set, such as in the middle of signing in, and WAKE_MINUTES if changed.
setting() { sed -n "s/^$1=//p" "$KIOSK/kiosk.conf" 2> /dev/null || true; }
DEBUG_PORT=$(setting DEBUG_PORT)
WAKE_MINUTES=$(setting WAKE_MINUTES)
cat > "$KIOSK/kiosk.conf" << EOF
# GuildFM's addresses, in order: the kiosk opens the first that answers.
URLS="$URLS"
# Outside the playback hours the screen is off, and a tap keeps it on for this long after the
# last touch.
WAKE_MINUTES=${WAKE_MINUTES:-5}
# A port for Chromium's remote debugging (on this Pi only, 127.0.0.1), such as 9222, to sign the
# kiosk in from a laptop through ssh -L. Leave it empty the rest of the time.
DEBUG_PORT=$DEBUG_PORT
EOF
install -m 644 "$SCREEN" "$KIOSK/screen.py"
install -m 644 "$SPLASH" "$KIOSK/splash.png"

cat > "$KIOSK/session" << 'EOF'
#!/bin/sh
# The kiosk's session: labwc with the kiosk's settings, started again if it stops, so a crash
# doesn't leave the screen on the login page.
while :; do
	/usr/bin/labwc-pi -C "$HOME/.config/guildfm-kiosk/labwc"
	sleep 2
done
EOF
chmod 755 "$KIOSK/session"

cat > "$KIOSK/run-browser" << 'EOF'
#!/bin/sh
# Shows GuildFM full screen on the first of its addresses that answers, and opens it again if
# Chromium stops, reading kiosk.conf each time. Started by the kiosk session, and stops with its
# labwc, so one started again doesn't end up with two.
PROFILE=$HOME/.local/share/guildfm-kiosk/chromium
mkdir -p "$PROFILE"

first_answering() {
	for url in $URLS; do
		if curl -fs -o /dev/null --connect-timeout 3 --max-time 8 "$url"; then
			echo "$url"
			return
		fi
	done
}

while kill -0 "$LABWC_PID" 2> /dev/null; do
	. "$HOME/.config/guildfm-kiosk/kiosk.conf"
	# Waits for GuildFM to answer, so starting before the network doesn't leave an error page.
	url=$(first_answering)
	if [ -z "$url" ]; then
		sleep 5
		continue
	fi
	# The kiosk is usually switched off at the wall: don't offer to restore pages after that.
	sed -i 's/"exited_cleanly":false/"exited_cleanly":true/; s/"exit_type":"[A-Za-z]*"/"exit_type":"Normal"/' \
		"$PROFILE/Default/Preferences" 2> /dev/null || true
	# Raspberry Pi OS turns screen reader support on for every page; nobody uses one here, and it
	# costs the Pi work on every change to the screen.
	chromium --kiosk --ozone-platform=wayland --user-data-dir="$PROFILE" \
		--no-first-run --noerrdialogs --password-store=basic --hide-crash-restore-bubble \
		--disable-pinch --overscroll-history-navigation=0 --disable-renderer-accessibility \
		${DEBUG_PORT:+--remote-debugging-port=$DEBUG_PORT} "$url" &
	browser=$!
	# Every minute, looks for a better address: guildfm.com back after the internet was down, or
	# the next one when this one stops answering. Moves when the same one is first twice running,
	# so one slow answer doesn't restart the screen.
	ticks=0
	seen=
	while kill -0 "$browser" 2> /dev/null; do
		sleep 5
		ticks=$((ticks + 1))
		[ $((ticks % 12)) -eq 0 ] || continue
		best=$(first_answering)
		if [ -z "$best" ] || [ "$best" = "$url" ]; then
			seen=
		elif [ "$best" = "$seen" ]; then
			kill "$browser"
		else
			seen=$best
		fi
	done
	wait "$browser"
	sleep 2
done
EOF
chmod 755 "$KIOSK/run-browser"

# kanshi also turns the screen again when the monitor is switched off and on.
cat > "$KIOSK/kanshi" << EOF
profile kiosk {
	output * enable transform $TRANSFORM
}
EOF

# The splash stays behind Chromium, so it shows until GuildFM opens, and while the kiosk waits for
# it. The screen's switching is logged: journalctl -t guildfm-kiosk-screen
cat > "$KIOSK/labwc/autostart" << EOF
kanshi --config $KIOSK/kanshi &
swaybg --image $KIOSK/splash.png --mode fill --color 1c1512 &
$KIOSK/run-browser &
sh -c 'while kill -0 \$LABWC_PID 2> /dev/null; do systemd-cat -t guildfm-kiosk-screen python3 $KIOSK/screen.py; sleep 5; done' &
EOF

{
	echo "XCURSOR_THEME=guildfm-blank"
	echo "XCURSOR_SIZE=24"
	grep "^XKB_" "$HOME/.config/labwc/environment" 2> /dev/null || true
} > "$KIOSK/labwc/environment"

# Touch reaches the page as touch rather than as a mouse, so lists scroll under a finger.
cat > "$KIOSK/labwc/rc.xml" << EOF
<?xml version="1.0"?>
<openbox_config xmlns="http://openbox.org/3.4/rc">
	<touch mouseEmulation="no"/>
	<libinput>
		<device category="touch">
			<calibrationMatrix>$MATRIX</calibrationMatrix>
		</device>
	</libinput>
</openbox_config>
EOF

echo "== No cursor: a cursor theme where every cursor is empty"
python3 - << 'EOF'
import os
import struct

theme = os.path.expanduser("~/.icons/guildfm-blank")
cursors = os.path.join(theme, "cursors")
os.makedirs(cursors, exist_ok=True)
size, image = 24, 0xFFFD0002
# An Xcursor file: its header, a table of one image, then the image, every pixel transparent.
blank = struct.pack("<4sIII", b"Xcur", 16, 0x10000, 1) + struct.pack("<III", image, size, 28)
blank += struct.pack("<9I", 36, image, size, 1, size, size, 0, 0, 0) + bytes(4 * size * size)
with open(os.path.join(cursors, "blank"), "wb") as file:
    file.write(blank)
# Every cursor name any installed theme has, so nothing falls back to a visible one.
names = {"default", "left_ptr", "pointer", "hand2", "text", "xterm", "wait", "watch", "grabbing"}
for root in ("/usr/share/icons", os.path.expanduser("~/.local/share/icons")):
    for other in os.listdir(root) if os.path.isdir(root) else []:
        if other != "guildfm-blank" and os.path.isdir(os.path.join(root, other, "cursors")):
            names.update(os.listdir(os.path.join(root, other, "cursors")))
for name in names - {"blank"}:
    link = os.path.join(cursors, name)
    if os.path.lexists(link):
        os.remove(link)
    os.symlink("blank", link)
with open(os.path.join(theme, "index.theme"), "w") as file:
    file.write("[Icon Theme]\nName=guildfm-blank\nComment=No cursor, for GuildFM's kiosk\n")
EOF

echo "== Chromium: no offers to save the password, translate, or sign in to Google"
sudo mkdir -p /etc/chromium/policies/managed
sudo tee /etc/chromium/policies/managed/guildfm-kiosk.json > /dev/null << 'EOF'
{
  "PasswordManagerEnabled": false,
  "TranslateEnabled": false,
  "AutofillAddressEnabled": false,
  "AutofillCreditCardEnabled": false,
  "BrowserSignin": 0,
  "DefaultNotificationsSetting": 2,
  "DefaultGeolocationSetting": 2,
  "CommandLineFlagSecurityWarningsEnabled": false
}
EOF

echo "== Wi-Fi power saving off, which drops GuildFM's live connection now and then"
sudo tee /etc/NetworkManager/conf.d/guildfm-kiosk.conf > /dev/null << 'EOF'
[connection]
wifi.powersave = 2
EOF

echo "== The screen's HDMI port always counts as connected"
# Monitors in standby, as the office's is outside the hours, tell the Pi they've been unplugged
# and then plugged back in, and labwc crashed setting the screen up again. Only the port the
# screen is on (bit 1 for HDMI 0, 2 for HDMI 1) may count as connected: a forced port with nothing
# on it becomes a made-up 1024x768 screen beside the real one, which takes Chromium and stops
# kanshi turning anything. "Connected" can't tell, since forcing a port fakes it, so the screen is
# the port with a monitor answering on it (its EDID). If the cable moves, run this again.
CMDLINE=/boot/firmware/cmdline.txt
PORT=$(sed -n 's/.*vc4\.force_hotplug=\([0-9]*\).*/\1/p' "$CMDLINE")
for n in 1 2; do
	for edid in /sys/class/drm/card*-HDMI-A-"$n"/edid; do
		[ "$(head -c 128 "$edid" 2> /dev/null | wc -c)" -gt 0 ] && PORT=$((1 << (n - 1)))
	done
done
PORT=${PORT:-1} # no monitor answering, and none chosen before: HDMI 0
echo "$PORT" | sudo tee /sys/module/vc4/parameters/force_hotplug > /dev/null
if grep -q "vc4.force_hotplug=" "$CMDLINE"; then
	sudo sed -i "s/vc4\.force_hotplug=[0-9]*/vc4.force_hotplug=$PORT/" "$CMDLINE"
else
	sudo sed -i "1 s/\$/ vc4.force_hotplug=$PORT/" "$CMDLINE"
fi

echo "== Starting up: GuildFM's splash, not Raspberry Pi's"
# No rainbow square from the firmware, and no raspberries or blinking cursor in the corner.
CONFIG=/boot/firmware/config.txt
grep -q "^disable_splash=1" "$CONFIG" ||
	printf '\n[all]\n# GuildFM kiosk: no rainbow square at power on\ndisable_splash=1\n' | sudo tee -a "$CONFIG" > /dev/null
for option in logo.nologo vt.global_cursor_default=0; do
	grep -q "$option" "$CMDLINE" || sudo sed -i "1 s/\$/ $option/" "$CMDLINE"
done
# Plymouth shows the splash. Nothing has turned the screen yet while the Pi starts up, so the
# picture is turned itself, the same way labwc turns the screen later. Plymouth runs from the
# initramfs, which is built again only when the theme changed, since that takes a minute or two.
THEME=/usr/share/plymouth/themes/guildfm
NEW=$(mktemp -d)
python3 - "$SPLASH" "$NEW/splash.png" "$ROTATION" << 'EOF'
import sys

from PIL import Image

source, target, rotation = sys.argv[1], sys.argv[2], int(sys.argv[3])
# As labwc's transforms: at 270 the picture turns a quarter clockwise, at 90 anticlockwise.
turn = {90: Image.Transpose.ROTATE_90, 180: Image.Transpose.ROTATE_180}
turn[270] = Image.Transpose.ROTATE_270
image = Image.open(source)
if rotation in turn:
    image = image.transpose(turn[rotation])
image.save(target)
EOF
cat > "$NEW/guildfm.plymouth" << EOF
[Plymouth Theme]
Name=GuildFM
Description=GuildFM's logo and Loading, turned for the kiosk's screen
ModuleName=script

[script]
ImageDir=$THEME
ScriptFile=$THEME/guildfm.script
EOF
cat > "$NEW/guildfm.script" << 'EOF'
Window.SetBackgroundTopColor(0.110, 0.082, 0.071);
Window.SetBackgroundBottomColor(0.110, 0.082, 0.071);
splash = Image("splash.png");
scale = Math.Min(Window.GetWidth() / splash.GetWidth(), Window.GetHeight() / splash.GetHeight());
splash = splash.Scale(splash.GetWidth() * scale, splash.GetHeight() * scale);
sprite = Sprite(splash);
sprite.SetX(Window.GetX() + (Window.GetWidth() - splash.GetWidth()) / 2);
sprite.SetY(Window.GetY() + (Window.GetHeight() - splash.GetHeight()) / 2);
EOF
if ! diff -rq "$NEW" "$THEME" > /dev/null 2>&1 || [ "$(sudo plymouth-set-default-theme)" != guildfm ]; then
	sudo mkdir -p "$THEME"
	sudo install -m 644 "$NEW"/* "$THEME"/
	sudo plymouth-set-default-theme guildfm
	echo "   Building the initramfs again, with the splash in it"
	sudo update-initramfs -u -k all
fi
rm -rf "$NEW"

echo "== Logging in to the kiosk session"
sudo tee /usr/share/wayland-sessions/guildfm-kiosk.desktop > /dev/null << EOF
[Desktop Entry]
Name=GuildFM kiosk
Comment=GuildFM full screen, and nothing else
Exec=$KIOSK/session
Type=Application
EOF
if ! grep -q "^autologin-user=$USER$" "$LIGHTDM"; then
	sudo raspi-config nonint do_boot_behaviour B4 # the desktop, logged in by itself
fi
login_to guildfm-kiosk

echo "Done: the kiosk tries $URLS, turned $ROTATION degrees, from the next start."

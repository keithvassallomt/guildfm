# GuildFM

Office music, voted on by everyone. GuildFM runs on a machine on the office network. People open it on their phones or laptops, request songs and vote on them, and it plays them on the office Sonos speakers. It also has AI radio stations with a DJ, and spoken announcements.

What it does is described in [stream.md](stream.md), and how it was built in [dev.md](dev.md).

## What you need

- **A machine that stays on**, on the office network (wired is best) and not on a VPN. These steps assume Linux (Debian or Ubuntu); anything that runs systemd will do.
- **The Sonos speakers**, with Spotify linked in the Sonos app. GuildFM plays to the biggest group of speakers, which is normally every room.
- **A Spotify account with Premium**, which owns a free Spotify developer app (below).
- **An OpenAI API key**, for the AI radio, the DJ, the voices and station covers.
- **An ElevenLabs API key** (optional), for the ElevenLabs account's own voices, and for making jingles in the jingle generator. That needs a plan that includes music, and a key allowed to use it.
- **Software:** git, [uv](https://docs.astral.sh/uv/) (it installs the right Python by itself), Node.js 22 or later, and ffmpeg. Without ffmpeg, everything works, but voices play quieter than the music.

## Setting up the Spotify app

1. Sign in to the [Spotify developer dashboard](https://developer.spotify.com/dashboard) with the Premium account, and create an app.
2. Add this redirect URI, exactly as written: `http://127.0.0.1:8000/auth/spotify/callback`. Spotify only accepts `127.0.0.1` or an HTTPS address here, which is why the office machine's account is connected through an SSH tunnel (see [Connecting Spotify](#connecting-spotify)).
3. Tick **Web API**, save, and copy the client ID and client secret.

The app is used for searching the catalogue. A Spotify account connected from Admin, Settings is only needed for importing playlists, and only playlists that account owns or collaborates on can be imported.

## The `.env` file

Copy `.env.example` to `.env` and fill it in. Every setting is explained in the file. The ones you must fill in:

- `OPENAI_API_KEY`
- `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET`
- `GUILDFM_SECRET_KEY`: make one with `openssl rand -hex 32`
- `GUILDFM_ADMIN_PASSWORD`: the password for the `admin` account, which is made the first time GuildFM starts

`ELEVENLABS_API_KEY` is optional. `.env` holds secrets: never commit it.

## Running it on your own machine

```sh
make install   # Python and front end dependencies
make dev       # the API and the front end, reloading as you change the code
```

`make dev` serves the front end at `http://<this machine>:5173`, which phones on the same network can open too. `make serve` builds the front end and runs GuildFM as it runs in the office, at `http://<this machine>:8000`. `make test` runs the tests and `make lint` checks the code. `make screenshots` takes the help's screenshots again, in a staged office that needs no speakers or keys (`make screenshots only="queue-*"` for some of them). Its songs, photos and covers were gathered once, with the keys in `.env`, by `uv run python -m tools.screenshots.fetch`; run that again after adding to `tools/screenshots/cast.py`.

## Installing it on the office machine

Run these on the office machine, as a user with sudo.

1. **Name the machine `guildfm`**, so people can open `http://guildfm.local` without knowing its address. That name is announced on the network over mDNS by Avahi:

   ```sh
   sudo hostnamectl set-hostname guildfm
   sudo apt install avahi-daemon ffmpeg git
   ```

2. **Make a `guildfm` user**, which GuildFM runs as. Give it sudo, since it's the account you'll log in as to look after GuildFM:

   ```sh
   sudo adduser guildfm
   sudo usermod -aG sudo guildfm
   ```

3. **As the `guildfm` user**, install uv and Node.js, then get GuildFM and build it:

   ```sh
   curl -LsSf https://astral.sh/uv/install.sh | sh   # then open a new shell, so uv is found
   # Node.js 22 or later, from https://nodejs.org (distributions often have an older one)
   git clone <the GuildFM repository> ~/guildfm
   cd ~/guildfm
   uv sync --no-dev --frozen
   (cd web && npm ci && npm run build)
   ```

4. **Fill in `~/guildfm/.env`** (see [above](#the-env-file)), and set `PORT=80` in it, so people can open GuildFM without a port. If you're moving GuildFM from another machine, bring its data now (see [Moving in](#moving-in)).

5. **Start it as a service**, so it starts at boot and starts again if it ever stops:

   ```sh
   sudo cp deploy/guildfm.service /etc/systemd/system/
   sudo systemctl enable --now guildfm
   ```

6. **Open `http://guildfm.local`** from a phone, and sign in as `admin`. Check Admin, Status: the speakers should be answering.

If the machine has a firewall, allow TCP port 80 and UDP port 5353 (mDNS) from the office network. If the speakers can't be found, put their addresses in `SONOS_HOSTS` in `.env`.

Some older Android phones can't open `.local` names. If one can't, use the machine's address instead (reserve one for it on the router, so it doesn't change).

## guildfm.com, through Cloudflare

People open GuildFM at `https://guildfm.com`. Browsers more and more insist on HTTPS, and Android 17 asks for Chrome's Local network permission before opening a name that leads to an address on the office network, so the name leads to Cloudflare, which passes visits on to the office machine:

- **The name:** `guildfm.com`'s DNS is at Cloudflare, which answers with its own public addresses and serves the certificate. Nothing in the office is opened to the internet.
- **The tunnel:** `cloudflared` on the office machine keeps a Cloudflare Tunnel open (`systemctl status cloudflared`), and Cloudflare sends `guildfm.com` through it to GuildFM on port 80. The tunnel also carries `ssh.guildfm.com` to the machine's SSH, for looking after it from anywhere through `cloudflared access ssh`. Its routes are set in Cloudflare's dashboard, as the tunnel's public hostnames; the machine only keeps the tunnel's token, in `/etc/cloudflared/token`.
- **Only the office gets in:** Cloudflare tells GuildFM each visitor's address. Everyone on the office Wi-Fi reaches the internet from the office's public address, which the machine looks up itself, and again when it changes, so they're let in. Anyone else gets a page saying to connect to TJardinePrivate, the API included. iPhones using iCloud Private Relay arrive from Apple's addresses instead, so that page also lets them in for the day by confirming their location (once an admin has set the office's) or by having Safari show GuildFM their real address. See `src/guildfm/office.py`.
- **On the office network:** the speakers fetch the DJ, jingles and announcements from GuildFM on port 80 by address, and the kiosk falls back to `http://10.240.1.61` when the internet is down. With `PUBLIC_URL=https://guildfm.com` in `.env`, GuildFM sends browsers that open a page over plain HTTP by name, such as `http://guildfm.local`, on to `https://guildfm.com`. Requests by address, like the speakers', are left alone.
- **The address:** the machine is set to 10.240.1.61 itself, since the router isn't ours to change. If the router ever hands that address to something else as well, the two will clash, so if the speakers stop playing the DJ and jingles, check that first.

Before the tunnel (0.1.4), `guildfm.com` pointed at the machine's private address, and Caddy served HTTPS with a Let's Encrypt certificate proved through Route 53. `sudo deploy/setup-https.sh` set that up, along with the fixed address and the nameservers in `/etc/resolv.conf`. Nothing reaches Caddy now, and with the DNS no longer in Route 53 its certificate can't renew, so it's switched off: `sudo systemctl disable --now caddy` (its settings stay in `deploy/Caddyfile`).

## The kiosk's Raspberry Pi

The kiosk is a Raspberry Pi 4 behind the portrait touchscreen (an iiyama PLT2236), running Raspberry Pi OS with the desktop, as `guildfm`, with passwordless sudo, at `guildfm-kiosk.local`. `deploy/setup-kiosk.sh` turns it into the kiosk: from power on it logs in to a session of its own with nothing but GuildFM, full screen in Chromium, turned to portrait with touch turned to match, and no cursor. Chromium starts again if it stops, and so does the session itself, so the kiosk never ends up on a login screen. From power on until GuildFM shows, the screen shows GuildFM's logo and "Loading…" (`deploy/kiosk-splash.png`), upright, instead of Raspberry Pi's splash and rainbow square: as the Pi starts up (a Plymouth theme, `guildfm`, with the picture turned for the screen), then behind Chromium while it waits for GuildFM. Copy the script, the screen helper and the splash over and run it:

```
scp deploy/setup-kiosk.sh deploy/kiosk-screen.py deploy/kiosk-splash.png guildfm@guildfm-kiosk.local:
ssh guildfm@guildfm-kiosk.local ./setup-kiosk.sh
ssh guildfm@guildfm-kiosk.local sudo systemctl reboot
```

**The screen at night.** Outside GuildFM's [playback hours](web/src/help/topics/playback-hours.md), and when Play hasn't got it playing after them, the screen is off. A tap wakes it, and it stays on until 5 minutes after the last touch (`WAKE_MINUTES` in `kiosk.conf`). The tap that wakes it doesn't reach the page, so nothing gets pressed in the dark. `deploy/kiosk-screen.py` does this, asking GuildFM's `/api/hours` every 30 seconds; until GuildFM has answered, the screen stays on, so a kiosk that can't reach it shows it. Its log: `journalctl -t guildfm-kiosk-screen` on the Pi. The office's monitor tells the Pi it's been unplugged when it goes into standby, which crashed the session, so the script also has the Pi treat the screen's HDMI port as always connected (`vc4.force_hotplug` in `/boot/firmware/cmdline.txt`). It picks the port the monitor answers on, so if the cable moves to the Pi's other HDMI port, run the script again and restart: until then the Pi makes up a 1024×768 screen on the old port, and the real one isn't turned to portrait.

**Addresses.** The kiosk opens the first address that answers: `https://guildfm.com`, then the office machine by its address, `http://10.240.1.61`, which still works when the office's internet or Cloudflare is down. (`http://guildfm.local` would be no use as a fallback, since GuildFM sends pages opened by name on to guildfm.com.) It waits until one answers, and every minute it looks again, moving when another has been first twice running, so it goes back to guildfm.com once that's back. To try others, list them after the command in order, such as a laptop running `make serve` last. Each address is a site of its own to the browser, so the kiosk needs signing in on each.

**Turning the screen.** `ROTATION=90` before `./setup-kiosk.sh` turns it another way: 270 suits the office's screen and is the default, 90 is for a portrait screen that comes out upside down at 270, and 0 or 180 are landscape. Touch turns with the picture. `./setup-kiosk.sh desktop` goes back to the normal desktop for looking after the Pi, and running it without `desktop` comes back. Its settings are in `~/.config/guildfm-kiosk` on the Pi, and the addresses are in `kiosk.conf` there.

**The network.** The Pi joins whichever saved network is in range, and a cable works with no setting up. To save another Wi-Fi network: `sudo nmcli connection add type wifi ifname wlan0 con-name Office ssid Office wifi-sec.key-mgmt wpa-psk wifi-sec.psk 'the password'`, with the network's name in place of both `Office`s.

**Signing it in.** Make the kiosk's account as the [help](web/src/help/topics/kiosk.md) describes. The Pi has no keyboard, so sign it in from a laptop through Chromium's debugging port: set `DEBUG_PORT=9222` in `kiosk.conf`, restart Chromium with `kill $(pgrep -o -x chromium)` (it opens again by itself, reading `kiosk.conf`), then run `ssh -N -L 9222:127.0.0.1:9222 guildfm@guildfm-kiosk.local` and open `chrome://inspect` in Chrome on the laptop. Inspect the GuildFM page and sign in there; for the other addresses, open each in a new tab from `chrome://inspect`, sign in, and close it. Empty `DEBUG_PORT` again and restart Chromium the same way. Stop only that oldest process, the browser itself, never every `chromium` with `pkill`: that also stops the process holding the cookies before it saves them, and the kiosk comes back signed out. A USB keyboard plugged into the Pi works too.

## Connecting Spotify

Only needed for importing playlists. Spotify only sends people back to `http://127.0.0.1:8000` after they sign in, which on the office machine is nothing, since GuildFM listens on port 80 there. Connect from a laptop through an SSH tunnel instead, so that address on the laptop reaches GuildFM on the office machine:

```sh
ssh -L 8000:127.0.0.1:80 guildfm@guildfm.local
```

Leave that running, then on the laptop open `http://127.0.0.1:8000/admin`, sign in, and connect from Settings. If the laptop runs GuildFM itself, stop it first, since the tunnel needs port 8000. Spotify asks for the account to be connected again about every six months, and Settings reminds you.

## Moving in

To bring everything from another machine (accounts, playlists, stations, jingles, covers, the Spotify connection and the play history), make a backup there:

```sh
make backup    # prints where the zip went
```

Copy the zip to the office machine, and unzip it into the data folder before GuildFM first starts there (or with it stopped):

```sh
mkdir -p ~/guildfm/data
unzip guildfm-*.zip -d ~/guildfm/data
```

To start fresh instead, sign in as `admin` and upload the jingles from `assets/jingles`: the system idents in Admin, Jingles, and each station's station idents in its editor.

## Looking after it

- **Admin, Status** shows whether the speakers and each service GuildFM uses are working, how many ElevenLabs credits are left this month, the backups, the disk space, and the latest problems.
- **Logs:** `journalctl -u guildfm -f` follows them, and `journalctl -u guildfm --since today` shows today's.
- **Restarting:** `sudo systemctl restart guildfm`. The music carries on through a restart, and GuildFM picks the speakers back up where it left them.
- **Updating:** as the `guildfm` user, run `./scripts/update.sh` in `~/guildfm`. It gets the latest code, rebuilds, makes a backup and restarts GuildFM (asking for your password to restart).

## Backups

GuildFM makes a backup every day: a zip of the database and the uploaded media (jingles, covers and profile photos). Jingles still waiting in the jingle generator are left out. It keeps the last 14, in `data/backups`. Backups on the same disk don't help if the disk dies, so point `BACKUP_DIR` in `.env` at another disk or a network share, or copy them off now and then. `make backup` makes one straight away.

To restore one:

```sh
sudo systemctl stop guildfm
unzip -o data/backups/guildfm-<date>.zip -d ~/guildfm/data
sudo systemctl start guildfm
```

## What it costs to run

- **OpenAI:** a request for each batch of songs a station picks, each line the DJ says and its voice, the music news every few hours, and one image for each station's cover. Usage shows at [platform.openai.com/usage](https://platform.openai.com/usage).
- **ElevenLabs** (only for its voices and the jingle generator): about 0.45 credits a character on `eleven_v4`, so about 67 credits for a typical DJ line. A DJ station talking every 3 songs through all of the office's hours uses about 69,000 credits a month. A clip is only made once for the same words in the same voice, so a repeating announcement costs nothing after the first time. Music for the jingle generator is charged by the length made, every time "Generate" or "Try again" is pressed. Writing descriptions with the AI button is an OpenAI call, like a DJ line.

## Installing it as an app

GuildFM installs as an app from `https://guildfm.com`, in its own window with its own icon: Chrome and Edge offer **Install** (on Android, in the browser's menu), and on an iPhone it's Safari's Share button, then Add to Home Screen. Profile explains how on each device. Outside the office, the app opens on the page saying to connect to TJardinePrivate, as the browser does.

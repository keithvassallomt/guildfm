"""Switches the kiosk's screen off outside GuildFM's playback hours, and on again for them, or
while Play has GuildFM playing after hours. Outside them, a tap wakes the screen for a few
minutes after the last touch.

While the screen is off it holds the touchscreen to itself, so the tap that wakes it only wakes
it: nothing on the page underneath gets pressed. It lets go once that finger is lifted.

Run by the kiosk session on the Raspberry Pi (setup-kiosk.sh installs it), with GuildFM's
addresses from kiosk.conf. Until one of them has answered, the screen stays on, so a kiosk that
can't reach GuildFM shows it rather than looking switched off. Standard library only, for the
Pi's Python 3.13."""

import fcntl
import json
import os
import select
import shlex
import struct
import subprocess
import time
import urllib.request
from pathlib import Path

CONF = Path(os.environ.get("KIOSK_CONF", Path.home() / ".config/guildfm-kiosk/kiosk.conf"))
ASK_EVERY = 30  # seconds between asking GuildFM about the hours
EVIOCGRAB = 0x40044590  # takes an input device for this program alone, or gives it back
EVENT = struct.Struct("llHHi")  # struct input_event: seconds, microseconds, type, code, value
EV_KEY, BTN_TOUCH = 0x01, 0x14A
INPUT_PROP_DIRECT = 1 << 1  # set for touchscreens, not touchpads


def settings() -> tuple[list[str], float]:
    """GuildFM's addresses, and how long a tap keeps the screen on in seconds, from kiosk.conf."""
    values = {}
    for line in CONF.read_text().splitlines():
        name, _, value = line.partition("=")
        if name.strip() and not name.lstrip().startswith("#"):
            values[name.strip()] = " ".join(shlex.split(value))
    return values.get("URLS", "").split(), float(values.get("WAKE_MINUTES") or 5) * 60


def guildfm_wants_the_screen(urls: list[str]) -> bool | None:
    """Whether GuildFM is in its hours or playing after them, from the first address that
    answers, or None if none does."""
    for url in urls:
        try:
            with urllib.request.urlopen(f"{url}/api/hours", timeout=4) as response:
                hours = json.load(response)
            return bool(hours["open"] or hours["after_hours_until"])
        except (OSError, ValueError, KeyError):
            continue
    return None


def open_touchscreen() -> int | None:
    """The touchscreen, opened for reading, or None if there isn't one. It comes and goes with
    the monitor, whose USB it hangs off."""
    for device in sorted(Path("/sys/class/input").glob("event*")):
        try:
            if int((device / "device/properties").read_text(), 16) & INPUT_PROP_DIRECT:
                return os.open(f"/dev/input/{device.name}", os.O_RDONLY | os.O_NONBLOCK)
        except (OSError, ValueError):
            continue
    return None


def switch(on: bool) -> None:
    subprocess.run(["wlopm", "--on" if on else "--off", "*"], check=False)


def compositor_running() -> bool:
    """Whether the labwc that started this is still there. Once it's gone, this stops too, so
    that a labwc started again doesn't get two of these fighting over the screen."""
    try:
        os.kill(int(os.environ["LABWC_PID"]), 0)
    except KeyError:
        return True  # started by hand, for a test
    except (OSError, ValueError):
        return False
    return True


def main() -> None:
    wanted_by_guildfm: bool | None = None  # its last answer; None until there's been one
    wake = 5 * 60.0  # how long a touch keeps the screen on, from kiosk.conf
    awake_until = 0.0  # a touch keeps the screen on until then, outside the hours
    next_ask = 0.0
    on: bool | None = None
    touch: int | None = None
    held = False  # the touchscreen is this program's alone
    finger_down = False

    while compositor_running():
        if time.monotonic() >= next_ask:
            urls, wake = settings()
            answer = guildfm_wants_the_screen(urls)
            if answer is not None:
                wanted_by_guildfm = answer
            next_ask = time.monotonic() + ASK_EVERY
            if on is not None:
                switch(on)  # again: a monitor can come back on by itself

        want = wanted_by_guildfm is not False or time.monotonic() < awake_until
        if want != on:
            on = want
            switch(on)
            print(f"Screen {'on' if on else 'off'}", flush=True)

        if touch is None:
            touch, held = open_touchscreen(), False
        if touch is None:
            time.sleep(1)
            continue
        hold = not on or (held and finger_down)
        try:
            if hold != held:
                fcntl.ioctl(touch, EVIOCGRAB, int(hold))
                held = hold
            if not select.select([touch], [], [], 1)[0]:
                continue
            data = os.read(touch, EVENT.size * 64)
        except BlockingIOError:
            continue
        except OSError:  # unplugged: the monitor went to sleep, say
            os.close(touch)
            touch = None
            continue
        for offset in range(0, len(data) - EVENT.size + 1, EVENT.size):
            _, _, kind, code, value = EVENT.unpack_from(data, offset)
            if kind == EV_KEY and code == BTN_TOUCH:
                finger_down = bool(value)
        awake_until = time.monotonic() + wake


if __name__ == "__main__":
    main()

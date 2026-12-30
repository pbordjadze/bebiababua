#!/usr/bin/env python3
"""Stops Kodi before it can take all of the Pi's memory (babua-memguard.service).

In Dec 2026 something Kodi loaded at start (the provider's programme guide) grew
until the Pi froze and its watchdog reset it, once a minute for weeks: no picture,
and too short-lived to look into. The kernel here has no per-service memory limit,
so this looks once a second. Kodi normally uses up to 150 MB and leaves 530 free; it
went from 100 to 600 MB within 10 s.

When free memory and Kodi are both past their limits, Kodi is killed, and systemd
starts it again. The third time within 30 minutes it stays stopped: the TV is dark,
but the box stays reachable. The health check starts it again after about 15 minutes
without an answer, so it recovers by itself once the cause is gone.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import babua_lib as B  # noqa: E402
import vitals as V  # noqa: E402

FREE_MB = 300                  # less free than this, and...
KODI_MB = 350                  # ...Kodi using more than this
WINDOW = 30 * 60
STOP_AT = 3                    # kills within WINDOW, then it stays stopped
TELL_EVERY = 6 * 3600          # each kind of alert at most this often


class Guard:
    def __init__(self):
        self.kills = []
        self.told = {}

    def check(self, now=None):
        """One look. Returns "killed", "stopped" or None."""
        free = V.mem_available_mb()
        if free is None or free >= FREE_MB:
            return None
        pid = V.find_pid("kodi.bin")
        usage = V.proc_usage(pid) if pid else None
        if not usage or usage[0] <= KODI_MB:
            return None
        # The whole unit at once: its start script never sees a crash, so Kodi's
        # "safe mode" isn't triggered.
        B.run(["systemctl", "kill", "--signal=KILL", "kodi"], timeout=20)
        now = time.monotonic() if now is None else now
        self.kills = [t for t in self.kills if now - t < WINDOW] + [now]
        what = f"Kodi used {usage[0]} MB with {free} MB free"
        if len(self.kills) >= STOP_AT:
            B.run(["systemctl", "stop", "kodi"], timeout=60)
            self.alert("Kodi stopped: out of memory",
                       f"{what}, {len(self.kills)} times in 30 min. The TV has no picture, but the box is up. "
                       "It is tried again about every 15 min.", 4, now)
            return "stopped"
        self.alert("Kodi restarted: out of memory", f"{what}; restarted it before the box froze.", 3, now)
        return "killed"

    def alert(self, title, message, priority, now):
        B.log(f"{title}: {message}")
        if now - self.told.get(title, -TELL_EVERY) < TELL_EVERY:
            return
        self.told[title] = now
        try:
            B.queue_notify(B.load_config(), title, message, priority, "warning")
        except Exception as exc:  # noqa: BLE001 - guarding matters more than telling
            B.log("alert failed:", repr(exc))


def main():
    guard = Guard()
    while True:
        try:
            guard.check()
        except Exception as exc:  # noqa: BLE001
            B.log("memguard:", repr(exc))
        time.sleep(1)


if __name__ == "__main__":
    main()

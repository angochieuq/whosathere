"""Lock/unlock detection for macOS and Linux.

Neither has an equivalent of Windows' session-change window message that
works without extra dependencies, so both are polled once a second: cheap,
and a second of latency is nothing against the 1.5s frame interval.
"""
import logging
import os
import subprocess
import sys
import threading
from typing import Callable

log = logging.getLogger(__name__)


def _mac_locked() -> bool:
    import Quartz  # pyobjc, already required by pystray on macOS

    session = Quartz.CGSessionCopyCurrentDictionary() or {}
    return bool(session.get("CGSSessionScreenIsLocked", 0))


def _linux_locked() -> bool:
    # systemd-logind's LockedHint; GNOME and KDE keep it up to date.
    session = os.environ.get("XDG_SESSION_ID") or "auto"
    out = subprocess.run(
        ["loginctl", "show-session", session, "-p", "LockedHint", "--value"],
        capture_output=True,
        text=True,
        timeout=5,
        check=True,
    )
    return out.stdout.strip() == "yes"


class PollingSessionTrigger:
    def __init__(self, is_locked: Callable[[], bool] | None = None, interval_s: float = 1.0):
        self._is_locked = is_locked or (_mac_locked if sys.platform == "darwin" else _linux_locked)
        self._interval = interval_s
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.error: Exception | None = None

    def start(self, on_lock: Callable[[], None], on_unlock: Callable[[], None]) -> None:
        try:
            locked = self._is_locked()
        except Exception as e:  # no logind, no Quartz: caller falls back to tray Arm
            self.error = e
            log.warning("session lock detection unavailable: %s", e)
            return
        self._stop.clear()

        def run() -> None:
            nonlocal locked
            while not self._stop.wait(self._interval):
                try:
                    now = self._is_locked()
                except Exception:
                    log.exception("lock state probe failed")
                    continue
                if now != locked:
                    locked = now
                    (on_lock if now else on_unlock)()

        self._thread = threading.Thread(target=run, daemon=True, name="session-poll")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

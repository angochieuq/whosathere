import logging
import os
import sys
import time

import cv2
import numpy as np

log = logging.getLogger(__name__)


def open_camera_privacy_settings() -> None:
    """Open the OS camera privacy settings (no-op on Linux: there is no
    system-wide camera permission to grant)."""
    if sys.platform == "win32":
        os.startfile("ms-settings:privacy-webcam")
    elif sys.platform == "darwin":
        import subprocess

        subprocess.Popen(
            ["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Camera"]
        )


def _backends() -> list[int]:
    """Capture backends to try, best first.

    DirectShow before Media Foundation on Windows. Measured on this project's
    dev machine, opening the same webcam at the same 640x480:

        MSMF   open = 23.3s   steady = 32ms/frame
        DSHOW  open =  0.3s   steady = 34ms/frame

    -- and the MSMF cost is paid on *every* open, not just the first (a second
    open right after a release measured 23.3s again). That matters more than it
    looks: Agent.step() releases the camera whenever the policy is DISARMED (a
    deliberate privacy choice, so the webcam LED is off when we're not
    watching), so every arm used to start with a ~23s blind window during which
    a stranger simply wasn't seen. Identical frame rate once open, so there is
    nothing to trade off.

    MSMF is kept as a fallback: DSHOW is the older API and some UVC devices
    (and most virtual cameras) only enumerate under Media Foundation.
    """
    if sys.platform == "win32":
        return [cv2.CAP_DSHOW, cv2.CAP_MSMF]
    return [cv2.CAP_ANY]


class Camera:
    def __init__(self, index: int = 0):
        self._index = index
        self._cap: cv2.VideoCapture | None = None
        self._next_retry = 0.0
        self._backoff = 1.0
        # Remembered across reopens so the fallback probe is paid at most once.
        self._backend: int | None = None

    def _open(self) -> None:
        if self._backend is not None:
            self._cap = cv2.VideoCapture(self._index, self._backend)
            return
        for backend in _backends():
            cap = cv2.VideoCapture(self._index, backend)
            if cap.isOpened():
                self._backend = backend
                self._cap = cap
                return
            cap.release()
            log.info("capture backend %s did not open camera %d", backend, self._index)
        # Nothing opened: hand back the last attempt so read() takes its normal
        # failure path (release + backoff) instead of needing a special case.
        self._cap = cv2.VideoCapture(self._index, _backends()[0])

    def read(self) -> np.ndarray | None:
        now = time.monotonic()
        if self._cap is None or not self._cap.isOpened():
            if now < self._next_retry:
                return None
            self._open()
        assert self._cap is not None
        ok, frame = self._cap.read()
        if not ok:
            self._cap.release()
            self._cap = None
            self._next_retry = now + self._backoff
            self._backoff = min(self._backoff * 2, 30.0)
            if self._backoff >= 30.0:
                # Failing for a while now. Drop the remembered backend so the
                # next open re-probes: the device may have been swapped for one
                # this backend can't see. Gated on the backoff ceiling because
                # re-probing is expensive when DSHOW is the one that's failing.
                self._backend = None
            return None
        self._backoff = 1.0
        return frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

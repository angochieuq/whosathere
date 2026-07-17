import os
import sys
import time

import cv2
import numpy as np


def open_camera_privacy_settings() -> None:
    """Open Windows camera privacy settings (no-op off-Windows)."""
    if sys.platform == "win32":
        os.startfile("ms-settings:privacy-webcam")


class Camera:
    def __init__(self, index: int = 0):
        self._index = index
        self._cap: cv2.VideoCapture | None = None
        self._next_retry = 0.0
        self._backoff = 1.0

    def _open(self) -> None:
        backend = cv2.CAP_MSMF if sys.platform == "win32" else cv2.CAP_ANY
        self._cap = cv2.VideoCapture(self._index, backend)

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
            return None
        self._backoff = 1.0
        return frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

import cv2
import numpy as np


class MotionGate:
    """Cheap frame-diff gate so face detection only runs when something moved."""

    def __init__(self, threshold: float = 6.0):
        self._threshold = threshold
        self._prev: np.ndarray | None = None

    def changed(self, frame_bgr: np.ndarray) -> bool:
        small = cv2.cvtColor(cv2.resize(frame_bgr, (80, 60)), cv2.COLOR_BGR2GRAY)
        if self._prev is None:
            self._prev = small
            return True
        diff = float(np.mean(cv2.absdiff(small, self._prev)))
        self._prev = small
        return diff > self._threshold

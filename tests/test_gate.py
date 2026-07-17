import numpy as np

from whosathere.vision.gate import MotionGate


def black(v=0):
    return np.full((120, 160, 3), v, dtype=np.uint8)


def test_first_frame_counts_as_motion():
    assert MotionGate().changed(black()) is True


def test_identical_frames_no_motion():
    g = MotionGate()
    g.changed(black())
    assert g.changed(black()) is False


def test_big_change_is_motion():
    g = MotionGate()
    g.changed(black(0))
    assert g.changed(black(200)) is True

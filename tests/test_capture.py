import sys

import pytest

from whosathere.capture.screen import active_window_title, grab_screenshot


def test_active_window_title_returns_str():
    assert isinstance(active_window_title(), str)


@pytest.mark.skipif(sys.platform != "win32", reason="needs a display")
def test_screenshot_is_png():
    data = grab_screenshot()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.hardware
def test_camera_reads_frame():
    from whosathere.capture.camera import Camera

    cam = Camera()
    frame = cam.read()
    cam.close()
    assert frame is not None and frame.ndim == 3

import sys

import pytest

from whosathere.capture.screen import active_window_title, grab_screenshot


def test_active_window_title_returns_str():
    assert isinstance(active_window_title(), str)


@pytest.mark.skipif(sys.platform != "win32", reason="needs a display")
def test_screenshot_is_jpeg():
    # JPEG, not PNG: a full-screen PNG runs 1-5MB vs ~300KB at JPEG q85,
    # and screenshots are the dominant disk cost of a long incident.
    data = grab_screenshot()
    assert data[:3] == b"\xff\xd8\xff"


@pytest.mark.hardware
def test_camera_reads_frame():
    from whosathere.capture.camera import Camera

    cam = Camera()
    frame = cam.read()
    cam.close()
    assert frame is not None and frame.ndim == 3


def test_open_camera_privacy_settings_noop_off_windows(monkeypatch):
    from whosathere.capture import camera

    monkeypatch.setattr(camera.sys, "platform", "linux")
    called = []
    monkeypatch.setattr(camera.os, "startfile", lambda path: called.append(path), raising=False)
    camera.open_camera_privacy_settings()
    assert called == []


def test_open_camera_privacy_settings_opens_ms_settings_on_windows(monkeypatch):
    from whosathere.capture import camera

    monkeypatch.setattr(camera.sys, "platform", "win32")
    called = []
    monkeypatch.setattr(camera.os, "startfile", lambda path: called.append(path), raising=False)
    camera.open_camera_privacy_settings()
    assert called == ["ms-settings:privacy-webcam"]

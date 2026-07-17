import sys
import time

import pytest

from whosathere.triggers.windows import WTS_SESSION_LOCK, WTS_SESSION_UNLOCK, decode_wts_event


def test_decode_lock():
    assert decode_wts_event(WTS_SESSION_LOCK) == "lock"


def test_decode_unlock():
    assert decode_wts_event(WTS_SESSION_UNLOCK) == "unlock"


def test_decode_other_is_none():
    assert decode_wts_event(0x1) is None


@pytest.mark.skipif(sys.platform != "win32", reason="win32 message pump")
def test_start_stop_terminates_pump_thread():
    from whosathere.triggers.windows import WindowsSessionTrigger

    t = WindowsSessionTrigger()
    t.start(lambda: None, lambda: None)
    t.stop()
    assert t._thread is not None
    t._thread.join(timeout=5)
    assert not t._thread.is_alive()


@pytest.mark.skipif(sys.platform != "win32", reason="win32 message pump")
def test_trigger_can_restart():
    from whosathere.triggers.windows import WindowsSessionTrigger

    t = WindowsSessionTrigger()
    for _ in range(2):
        t.start(lambda: None, lambda: None)
        time.sleep(0.2)
        t.stop()
        t._thread.join(timeout=5)
        assert not t._thread.is_alive()


@pytest.mark.skipif(sys.platform != "win32", reason="win32 message pump")
def test_start_surfaces_setup_failure_instead_of_dying_silently(monkeypatch):
    import win32ts

    from whosathere.triggers.windows import WindowsSessionTrigger

    def boom(*args, **kwargs):
        raise RuntimeError("simulated WTS failure")

    monkeypatch.setattr(win32ts, "WTSRegisterSessionNotification", boom)

    t = WindowsSessionTrigger()
    t.start(lambda: None, lambda: None)  # start() waits for _ready internally
    assert t.error is not None
    assert "simulated WTS failure" in str(t.error)
    assert t._hwnd is None
    t._thread.join(timeout=5)
    assert not t._thread.is_alive()
    t.stop()  # must not hang or raise even though setup never completed

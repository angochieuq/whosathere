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


def test_polling_trigger_reports_transitions_only():
    import threading

    from whosathere.triggers.polling import PollingSessionTrigger

    states = iter([False, False, True, True, False])  # first value = state at start
    events, done = [], threading.Event()

    def is_locked():
        try:
            return next(states)
        except StopIteration:
            done.set()
            return False

    t = PollingSessionTrigger(is_locked, interval_s=0.01)
    t.start(lambda: events.append("lock"), lambda: events.append("unlock"))
    assert done.wait(5)
    t.stop()
    assert t.error is None
    assert events == ["lock", "unlock"]


def test_polling_trigger_surfaces_unavailable_probe():
    from whosathere.triggers.polling import PollingSessionTrigger

    def boom():
        raise FileNotFoundError("loginctl")

    t = PollingSessionTrigger(boom)
    t.start(lambda: None, lambda: None)
    assert isinstance(t.error, FileNotFoundError)
    t.stop()

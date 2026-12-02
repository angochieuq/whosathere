import sys

import pytest

from whosathere.app.single_instance import SingleInstance


def test_acquire_returns_true_off_windows(monkeypatch):
    """Off-Windows (tests/CI), acquire() is a no-op that always succeeds."""
    monkeypatch.setattr(sys, "platform", "linux")
    inst = SingleInstance("WhoSatHere_Test_Mutex_Noop")
    assert inst.acquire() is True
    assert inst.already_running is False
    inst.release()  # must not raise even though nothing was acquired


@pytest.mark.skipif(sys.platform != "win32", reason="needs a real Windows named mutex")
def test_second_acquire_in_same_process_fails_on_windows():
    first = SingleInstance("Global\\WhoSatHere_Test_Mutex")
    second = SingleInstance("Global\\WhoSatHere_Test_Mutex")
    try:
        assert first.acquire() is True
        assert first.already_running is False
        assert second.acquire() is False
        assert second.already_running is True
    finally:
        first.release()
        second.release()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file lock")
def test_second_acquire_fails_on_posix():
    first = SingleInstance("WhoSatHere_Test_Lock")
    second = SingleInstance("WhoSatHere_Test_Lock")
    try:
        assert first.acquire() is True
        assert second.acquire() is False
        assert second.already_running is True
    finally:
        first.release()
        second.release()
    third = SingleInstance("WhoSatHere_Test_Lock")
    assert third.acquire() is True  # released locks can be taken again
    third.release()

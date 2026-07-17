import sys

from whosathere.app.autostart import autostart_command


def test_autostart_command_points_at_current_interpreter():
    cmd = autostart_command()
    assert sys.executable in cmd
    assert cmd.endswith("run")


def test_autostart_command_uses_frozen_exe_directly(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    cmd = autostart_command()
    assert sys.executable in cmd
    assert cmd.endswith("run")
    assert "-m whosathere" not in cmd

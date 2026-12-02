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


def test_linux_autostart_entry_roundtrip(monkeypatch, tmp_path):
    from whosathere.app import autostart

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert autostart.autostart_enabled() is False
    autostart.enable_autostart()
    entry = (tmp_path / "autostart" / "whosathere.desktop").read_text(encoding="utf-8")
    assert f"Exec={autostart.autostart_command()}" in entry
    assert autostart.autostart_enabled() is True
    autostart.disable_autostart()
    autostart.disable_autostart()  # removing twice must not raise
    assert autostart.autostart_enabled() is False


def test_macos_autostart_launch_agent(monkeypatch, tmp_path):
    import plistlib
    from pathlib import Path

    from whosathere.app import autostart

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    autostart.enable_autostart()
    plist = tmp_path / "Library" / "LaunchAgents" / "com.whosathere.agent.plist"
    data = plistlib.loads(plist.read_bytes())
    assert data["ProgramArguments"] == autostart.autostart_argv()
    assert data["RunAtLoad"] is True
    assert autostart.autostart_enabled() is True
    autostart.disable_autostart()
    assert not plist.exists()

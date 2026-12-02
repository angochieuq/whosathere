import socket
from pathlib import Path

from whosathere.config import Config, device_label, ensure_config, load_config


def test_defaults():
    cfg = Config()
    assert cfg.frame_interval_s == 1.5
    assert cfg.suspect_frames == 3
    assert cfg.suspect_window_s == 10.0
    assert cfg.grace_period_s == 60.0
    assert cfg.match_threshold == 0.42
    assert cfg.screenshot_interval_s == 5.0
    assert cfg.incident_quota_mb == 500
    assert cfg.arm_on_lock is True
    assert cfg.telegram.enabled is False
    assert cfg.zalo.enabled is False
    assert cfg.zalo.chat_id == ""
    assert cfg.email.enabled is False
    assert cfg.email.smtp_host == ""
    assert cfg.email.smtp_port == 587
    assert cfg.email.username == ""
    assert cfg.email.to == ""
    assert cfg.email.use_tls is True
    assert cfg.webhook_url == ""
    assert cfg.device_name == ""


def test_device_label_uses_configured_name():
    assert device_label(Config(device_name="PC HOME")) == "PC HOME"


def test_device_label_strips_whitespace():
    assert device_label(Config(device_name="  PC DTA  ")) == "PC DTA"


def test_device_label_falls_back_to_hostname_when_unset():
    assert device_label(Config()) == socket.gethostname()


def test_load_missing_file_returns_defaults(tmp_path: Path):
    cfg = load_config(tmp_path / "nope.yaml")
    assert cfg == Config()


def test_load_roundtrip(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text("frame_interval_s: 2.0\ntelegram:\n  enabled: true\n  chat_id: '123'\n")
    cfg = load_config(p)
    assert cfg.frame_interval_s == 2.0
    assert cfg.telegram.enabled is True
    assert cfg.telegram.chat_id == "123"


def test_ensure_config_creates_default_file_when_missing(tmp_path: Path):
    p = tmp_path / "config.yaml"
    assert not p.exists()
    result = ensure_config(p)
    assert result == p
    assert p.exists()
    cfg = load_config(p)
    assert cfg == Config()


def test_ensure_config_does_not_overwrite_existing_file(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text("frame_interval_s: 9.0\n")
    ensure_config(p)
    cfg = load_config(p)
    assert cfg.frame_interval_s == 9.0


def test_load_config_stays_pure_and_does_not_write(tmp_path: Path):
    p = tmp_path / "config.yaml"
    load_config(p)
    assert not p.exists()


def test_app_data_dir_per_platform(monkeypatch, tmp_path):
    import sys

    from whosathere.config import app_data_dir

    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(sys, "platform", "darwin")
    assert app_data_dir() == tmp_path / "Library" / "Application Support" / "WhoSatHere"
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert app_data_dir() == tmp_path / "xdg" / "WhoSatHere"
    monkeypatch.delenv("XDG_DATA_HOME")
    assert app_data_dir() == tmp_path / ".local" / "share" / "WhoSatHere"

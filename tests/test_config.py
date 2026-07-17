from pathlib import Path

from whosathere.config import Config, load_config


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
    assert cfg.webhook_url == ""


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

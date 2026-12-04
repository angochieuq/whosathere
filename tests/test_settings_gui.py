import pytest

from whosathere.app.settings_gui import save_general_settings
from whosathere.config import load_config


def test_save_general_settings(tmp_path):
    p = tmp_path / "config.yaml"
    save_general_settings("  PC HOME ", "12,5", p)
    cfg = load_config(p)
    assert cfg.device_name == "PC HOME" and cfg.min_presence_s == 12.5


@pytest.mark.parametrize("bad", ["", "abc", "-1", "601"])
def test_save_general_settings_rejects_bad_seconds(tmp_path, bad):
    with pytest.raises(ValueError):
        save_general_settings("x", bad, tmp_path / "config.yaml")

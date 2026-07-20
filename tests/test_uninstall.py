from pathlib import Path

import pytest

import whosathere.app.uninstall as uninstall_mod
from whosathere.app.uninstall import KEYRING_USERS, uninstall_cleanup


class FakeKeyring:
    """Stands in for the keyring module: starts with all three secrets stored."""

    class errors:
        class PasswordDeleteError(Exception):
            pass

    def __init__(self, stored=None):
        self.stored = set(KEYRING_USERS if stored is None else stored)
        self.deleted = []

    def delete_password(self, service, user):
        assert service == "whosathere"
        if user not in self.stored:
            raise self.errors.PasswordDeleteError(user)
        self.stored.discard(user)
        self.deleted.append(user)


@pytest.fixture
def fake_env(monkeypatch, tmp_path):
    kr = FakeKeyring()
    monkeypatch.setattr(uninstall_mod, "_keyring", lambda: kr)
    calls = []
    monkeypatch.setattr(
        uninstall_mod, "disable_autostart", lambda: calls.append("autostart")
    )
    data = tmp_path / "WhoSatHere"
    data.mkdir()
    (data / "config.yaml").write_text("x", encoding="utf-8")
    (data / "incidents").mkdir()
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    (desktop / "WhoSatHere.lnk").write_bytes(b"lnk")
    return kr, calls, data, desktop


def test_cleanup_removes_autostart_and_secrets(fake_env):
    kr, calls, data, desktop = fake_env
    steps = uninstall_cleanup(delete_data=False, data_dir=data, desktop_dir=desktop)
    assert calls == ["autostart"]
    assert sorted(kr.deleted) == sorted(KEYRING_USERS)
    assert data.exists()  # delete_data=False keeps everything
    assert isinstance(steps, list) and steps


def test_cleanup_deletes_data_dir_when_asked(fake_env):
    kr, calls, data, desktop = fake_env
    uninstall_cleanup(delete_data=True, data_dir=data, desktop_dir=desktop)
    assert not data.exists()


def test_cleanup_removes_desktop_shortcut(fake_env):
    kr, calls, data, desktop = fake_env
    uninstall_cleanup(delete_data=False, data_dir=data, desktop_dir=desktop)
    assert not (desktop / "WhoSatHere.lnk").exists()


def test_cleanup_survives_missing_secrets_and_shortcut(monkeypatch, tmp_path):
    kr = FakeKeyring(stored=())  # nothing in the credential manager
    monkeypatch.setattr(uninstall_mod, "_keyring", lambda: kr)
    monkeypatch.setattr(uninstall_mod, "disable_autostart", lambda: None)
    desktop = tmp_path / "Desktop"  # doesn't even exist
    steps = uninstall_cleanup(
        delete_data=True, data_dir=tmp_path / "missing", desktop_dir=desktop
    )
    assert kr.deleted == []
    assert isinstance(steps, list)


def test_cleanup_survives_keyring_backend_failure(monkeypatch, tmp_path):
    def boom():
        raise RuntimeError("no keyring backend")

    monkeypatch.setattr(uninstall_mod, "_keyring", boom)
    monkeypatch.setattr(uninstall_mod, "disable_autostart", lambda: None)
    steps = uninstall_cleanup(
        delete_data=False, data_dir=tmp_path, desktop_dir=tmp_path
    )
    assert isinstance(steps, list)


def test_cleanup_survives_autostart_failure(fake_env, monkeypatch):
    kr, calls, data, desktop = fake_env

    def boom():
        raise OSError("registry unavailable")

    monkeypatch.setattr(uninstall_mod, "disable_autostart", boom)
    steps = uninstall_cleanup(delete_data=False, data_dir=data, desktop_dir=desktop)
    # keyring cleanup still ran despite the registry failure
    assert sorted(kr.deleted) == sorted(KEYRING_USERS)
    assert isinstance(steps, list)

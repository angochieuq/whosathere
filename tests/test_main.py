import logging
import sys

from whosathere.app import main as main_module


def test_no_args_defaults_to_run_command(monkeypatch):
    """Double-clicking the frozen exe invokes it with no argv — that should
    behave like `whosathere run`, not fail argparse's required subcommand."""
    monkeypatch.setattr(sys, "argv", ["whosathere.exe"])
    called = {}

    def fake_cmd_run():
        called["ran"] = True
        return 0

    monkeypatch.setattr(main_module, "cmd_run", fake_cmd_run)
    assert main_module.main() == 0
    assert called.get("ran") is True


def test_setup_subcommand_routes_to_cmd_setup(monkeypatch):
    """`whosathere setup` re-runs the first-run wizard on demand."""
    monkeypatch.setattr(sys, "argv", ["whosathere", "setup"])
    called = {}

    def fake_cmd_setup():
        called["ran"] = True
        return 0

    monkeypatch.setattr(main_module, "cmd_setup", fake_cmd_setup)
    assert main_module.main() == 0
    assert called.get("ran") is True


def test_cmd_setup_returns_1_when_wizard_not_finished(monkeypatch):
    monkeypatch.setattr(
        "whosathere.app.setup_wizard.run_setup_wizard", lambda: False
    )
    assert main_module.cmd_setup() == 1


def test_cmd_setup_returns_0_when_wizard_finished(monkeypatch):
    monkeypatch.setattr(
        "whosathere.app.setup_wizard.run_setup_wizard", lambda: True
    )
    assert main_module.cmd_setup() == 0


def test_faces_list_subcommand_routes_to_cmd_faces(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["whosathere", "faces", "list"])
    called = {}

    def fake_cmd_faces(action, name=None):
        called["action"] = action
        called["name"] = name
        return 0

    monkeypatch.setattr(main_module, "cmd_faces", fake_cmd_faces)
    assert main_module.main() == 0
    assert called == {"action": "list", "name": None}


def test_faces_remove_subcommand_routes_to_cmd_faces_with_name(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["whosathere", "faces", "remove", "anh"])
    called = {}

    def fake_cmd_faces(action, name=None):
        called["action"] = action
        called["name"] = name
        return 0

    monkeypatch.setattr(main_module, "cmd_faces", fake_cmd_faces)
    assert main_module.main() == 0
    assert called == {"action": "remove", "name": "anh"}


def test_cmd_faces_list_on_empty_store_prints_sane_message(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(main_module, "app_data_dir", lambda: tmp_path)
    assert main_module.cmd_faces("list") == 0
    out = capsys.readouterr().out
    assert "no enrolled owners" in out


def test_cmd_faces_list_prints_names(tmp_path, monkeypatch, capsys):
    from whosathere.enroll.store import OwnerStore

    import numpy as np

    monkeypatch.setattr(main_module, "app_data_dir", lambda: tmp_path)
    OwnerStore(tmp_path / "owners.npz").save("anh", [np.ones(512, dtype=np.float32)])
    assert main_module.cmd_faces("list") == 0
    out = capsys.readouterr().out
    assert "anh" in out


def test_cmd_faces_remove_existing_returns_0(tmp_path, monkeypatch, capsys):
    from whosathere.enroll.store import OwnerStore

    import numpy as np

    monkeypatch.setattr(main_module, "app_data_dir", lambda: tmp_path)
    OwnerStore(tmp_path / "owners.npz").save("anh", [np.ones(512, dtype=np.float32)])
    assert main_module.cmd_faces("remove", "anh") == 0
    assert "removed" in capsys.readouterr().out


def test_cmd_faces_remove_missing_returns_1(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(main_module, "app_data_dir", lambda: tmp_path)
    assert main_module.cmd_faces("remove", "nobody") == 1
    assert "not found" in capsys.readouterr().out


def test_set_zalo_token_subcommand_routes_to_cmd(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["whosathere", "set-zalo-token", "TOK"])
    called = {}

    def fake_cmd_set_zalo_token(token):
        called["token"] = token
        return 0

    monkeypatch.setattr(main_module, "cmd_set_zalo_token", fake_cmd_set_zalo_token)
    assert main_module.main() == 0
    assert called == {"token": "TOK"}


def test_cmd_set_zalo_token_invokes_keyring_setter(monkeypatch, capsys):
    captured = {}
    monkeypatch.setattr(
        "whosathere.notify.zalo.set_zalo_token",
        lambda tok: captured.setdefault("token", tok),
    )
    assert main_module.cmd_set_zalo_token("hunter2") == 0
    assert captured == {"token": "hunter2"}
    assert "Credential Manager" in capsys.readouterr().out


def test_set_email_password_subcommand_routes_to_cmd(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["whosathere", "set-email-password", "secret"])
    called = {}

    def fake_cmd_set_email_password(password):
        called["password"] = password
        return 0

    monkeypatch.setattr(main_module, "cmd_set_email_password", fake_cmd_set_email_password)
    assert main_module.main() == 0
    assert called == {"password": "secret"}


def test_cmd_set_email_password_invokes_keyring_setter(monkeypatch, capsys):
    captured = {}
    monkeypatch.setattr(
        "whosathere.notify.email.set_email_password",
        lambda pw: captured.setdefault("password", pw),
    )
    assert main_module.cmd_set_email_password("hunter2") == 0
    assert captured == {"password": "hunter2"}


def test_first_run_reloads_config_written_by_wizard(tmp_path, monkeypatch):
    """Fresh install: the wizard saves notifier settings (zalo.enabled,
    chat_id, keyring token) into config.yaml while it runs. The run path
    must reload the config afterwards — the copy read before the wizard has
    every channel disabled, so building notifiers from it dispatched every
    first-run alert to zero channels ("alert_dispatch", "results": {})."""
    import numpy as np

    from whosathere.config import load_config, save_config
    from whosathere.enroll.store import OwnerStore

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    def fake_wizard():
        OwnerStore(tmp_path / "WhoSatHere" / "owners.npz").save(
            "anh", [np.ones(512, dtype=np.float32)]
        )
        cfg = load_config()
        cfg.zalo.enabled = True
        cfg.zalo.chat_id = "abc123"
        save_config(cfg)
        return True

    monkeypatch.setattr("whosathere.app.setup_wizard.run_setup_wizard", fake_wizard)
    cfg, owners = main_module._load_config_and_owners(logging.getLogger("test"))
    assert cfg is not None
    assert cfg.zalo.enabled is True
    assert cfg.zalo.chat_id == "abc123"
    assert len(owners) == 1


def test_load_config_and_owners_returns_none_when_wizard_declined(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr("whosathere.app.setup_wizard.run_setup_wizard", lambda: False)
    cfg, owners = main_module._load_config_and_owners(logging.getLogger("test"))
    assert cfg is None
    assert owners is None
    assert "error:" in capsys.readouterr().err


def test_cmd_run_returns_0_when_another_instance_already_running(monkeypatch, capsys):
    """When SingleInstance reports another instance already holds the mutex,
    cmd_run must exit cleanly (0) without touching the camera/tray/agent."""

    class FakeInstance:
        def __init__(self):
            self.already_running = True
            self.released = False

        def acquire(self):
            return False

        def release(self):
            self.released = True

    fake = FakeInstance()
    monkeypatch.setattr(
        "whosathere.app.single_instance.SingleInstance", lambda *a, **kw: fake
    )
    shown = {}
    if sys.platform == "win32":
        import ctypes

        monkeypatch.setattr(
            ctypes.windll.user32,
            "MessageBoxW",
            lambda *a, **kw: shown.setdefault("called", True),
        )

    assert main_module.cmd_run() == 0
    assert "already running" in capsys.readouterr().err.lower()
    assert fake.released is True
    if sys.platform == "win32":
        assert shown.get("called") is True


def test_zalo_command_step(monkeypatch):
    from whosathere.policy.engine import State

    class FakeAgent:
        class policy:
            state = State.ARMED

        disarmed = 0

        def disarm(self):
            self.disarmed += 1

    class FakeNotifier:
        def __init__(self):
            self.sent = []

        def send(self, alert):
            self.sent.append(alert.title)

    texts, sleeps = [], []
    monkeypatch.setattr("whosathere.notify.zalo.poll_texts", lambda token, chat_id: texts)
    agent, notifier = FakeAgent(), FakeNotifier()

    def step():
        main_module.zalo_command_step(agent, notifier, "TOK", "42", "PC1", sleep=sleeps.append)

    texts[:] = ["tắt canh"]
    step()
    assert agent.disarmed == 1 and "PC1" in notifier.sent[-1] and sleeps == []

    texts[:] = ["tat canh pc1"]
    step()
    assert agent.disarmed == 2 and sleeps == []

    # another tool's command, then another machine's: hand it back, back off
    for other in ("im alice 2h", "tat canh PC HOME"):
        texts[:] = [other]
        step()
    assert agent.disarmed == 2 and len(notifier.sent) == 4 and sleeps == [60, 60]

    FakeAgent.policy.state = State.DISARMED  # off guard: never touch the bot
    texts[:] = ["tat canh"]
    step()
    assert agent.disarmed == 2 and sleeps == [60, 60, 5]

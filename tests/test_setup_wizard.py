import numpy as np
import pytest

from whosathere.app.setup_wizard import (
    EnrollCollector,
    alert_title,
    resolve_email_settings,
    save_email_settings,
    save_telegram_settings,
    save_zalo_settings,
    send_test_email,
    send_test_telegram,
    send_test_zalo,
)
from whosathere.config import EmailConfig, load_config
from whosathere.enroll.store import OwnerStore


def unit(seed):
    rng = np.random.default_rng(seed)
    v = rng.normal(size=512).astype(np.float32)
    return v / np.linalg.norm(v)


class FakePipeline:
    """Returns embeddings() results from a pre-baked queue, one call per feed()."""

    def __init__(self, per_frame):
        self._per_frame = list(per_frame)
        self.calls = 0

    def embeddings(self, frame):
        self.calls += 1
        return self._per_frame.pop(0)


def test_collector_counts_only_single_face_frames():
    per_frame = [[unit(1)], [], [unit(2), unit(3)], [unit(4)]]
    c = EnrollCollector(FakePipeline(per_frame), shots=2)
    frame = np.zeros((4, 4, 3), np.uint8)

    assert c.feed(frame) == 1  # 1 face -> kept
    assert c.done is False
    assert c.feed(frame) == 1  # 0 faces -> skipped
    assert c.feed(frame) == 1  # 2 faces -> skipped
    assert c.feed(frame) == 2  # 1 face -> kept, now done
    assert c.done is True


def test_collector_stops_feeding_once_done():
    pipeline = FakePipeline([[unit(1)], [unit(2)]])
    c = EnrollCollector(pipeline, shots=1)
    frame = np.zeros((4, 4, 3), np.uint8)
    assert c.feed(frame) == 1
    assert c.done is True
    # second feed must be a no-op (and must not run detection again)
    assert c.feed(frame) == 1
    assert pipeline.calls == 1


def test_collector_ignores_none_frames():
    c = EnrollCollector(FakePipeline([]), shots=1)
    assert c.feed(None) == 0
    assert c.done is False


def test_collector_save_writes_to_store(tmp_path):
    per_frame = [[unit(1)], [unit(2)]]
    c = EnrollCollector(FakePipeline(per_frame), shots=2)
    frame = np.zeros((4, 4, 3), np.uint8)
    c.feed(frame)
    c.feed(frame)
    store = OwnerStore(tmp_path / "owners.npz")
    n = c.save(store, "owner")
    assert n == 2
    assert store.load_all().shape == (2, 512)
    assert store.names() == ["owner"]


def test_collector_save_is_noop_with_no_samples(tmp_path):
    c = EnrollCollector(FakePipeline([]), shots=8)
    store = OwnerStore(tmp_path / "owners.npz")
    assert c.save(store, "owner") == 0
    assert not (tmp_path / "owners.npz").exists()


def test_save_telegram_settings_stores_token_and_config(tmp_path, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        "whosathere.app.setup_wizard.set_telegram_token", lambda tok: captured.setdefault("token", tok)
    )
    cfg_path = tmp_path / "config.yaml"

    save_telegram_settings("MYTOKEN", "12345", config_path=cfg_path)

    assert captured["token"] == "MYTOKEN"
    cfg = load_config(cfg_path)
    assert cfg.telegram.enabled is True
    assert cfg.telegram.chat_id == "12345"


def test_save_telegram_settings_never_writes_token_to_config_file(tmp_path, monkeypatch):
    monkeypatch.setattr("whosathere.app.setup_wizard.set_telegram_token", lambda tok: None)
    cfg_path = tmp_path / "config.yaml"

    save_telegram_settings("SUPER-SECRET-TOKEN", "1", config_path=cfg_path)

    assert "SUPER-SECRET-TOKEN" not in cfg_path.read_text(encoding="utf-8")


def test_send_test_telegram_success(httpx_mock):
    httpx_mock.add_response(url="https://api.telegram.org/botTOK/sendMessage", json={"ok": True})
    ok, msg = send_test_telegram("TOK", "42")
    assert ok is True
    assert "TOK" not in msg


def test_alert_title_carries_the_device_name(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("device_name: PC DTA\n", encoding="utf-8")
    assert alert_title(cfg_path) == "WhoSatHere [PC DTA]"


def test_send_test_telegram_names_the_machine(httpx_mock, tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("device_name: PC HOME\n", encoding="utf-8")
    httpx_mock.add_response(url="https://api.telegram.org/botTOK/sendMessage", json={"ok": True})

    ok, _ = send_test_telegram("TOK", "42", config_path=cfg_path)

    assert ok is True
    # form-encoded body, so the space arrives as "+"
    assert b"WhoSatHere+%5BPC+HOME%5D" in httpx_mock.get_request().read()


def test_send_test_telegram_failure_never_leaks_token(httpx_mock):
    httpx_mock.add_response(
        url="https://api.telegram.org/botSECRETTOKEN/sendMessage", status_code=500
    )
    ok, msg = send_test_telegram("SECRETTOKEN", "42")
    assert ok is False
    assert "SECRETTOKEN" not in msg


def test_save_zalo_settings_stores_token_and_config(tmp_path, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        "whosathere.app.setup_wizard.set_zalo_token", lambda tok: captured.setdefault("token", tok)
    )
    cfg_path = tmp_path / "config.yaml"

    save_zalo_settings("MYTOKEN", "12345", config_path=cfg_path)

    assert captured["token"] == "MYTOKEN"
    cfg = load_config(cfg_path)
    assert cfg.zalo.enabled is True
    assert cfg.zalo.chat_id == "12345"


def test_save_zalo_settings_never_writes_token_to_config_file(tmp_path, monkeypatch):
    monkeypatch.setattr("whosathere.app.setup_wizard.set_zalo_token", lambda tok: None)
    cfg_path = tmp_path / "config.yaml"

    save_zalo_settings("SUPER-SECRET-TOKEN", "1", config_path=cfg_path)

    assert "SUPER-SECRET-TOKEN" not in cfg_path.read_text(encoding="utf-8")


def test_send_test_zalo_success(httpx_mock):
    httpx_mock.add_response(
        url="https://bot-api.zaloplatforms.com/botTOK/sendMessage", json={"ok": True}
    )
    ok, msg = send_test_zalo("TOK", "42")
    assert ok is True
    assert "TOK" not in msg


def test_send_test_zalo_failure_never_leaks_token(httpx_mock):
    httpx_mock.add_response(
        url="https://bot-api.zaloplatforms.com/botSECRETTOKEN/sendMessage", status_code=500
    )
    ok, msg = send_test_zalo("SECRETTOKEN", "42")
    assert ok is False
    assert "SECRETTOKEN" not in msg


def test_save_email_settings_stores_password_and_config(tmp_path, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        "whosathere.app.setup_wizard.set_email_password",
        lambda pw: captured.setdefault("password", pw),
    )
    cfg_path = tmp_path / "config.yaml"

    save_email_settings(
        "smtp.example.com",
        587,
        "me@example.com",
        "MYPASSWORD",
        "you@example.com",
        True,
        config_path=cfg_path,
    )

    assert captured["password"] == "MYPASSWORD"
    cfg = load_config(cfg_path)
    assert cfg.email.enabled is True
    assert cfg.email.smtp_host == "smtp.example.com"
    assert cfg.email.smtp_port == 587
    assert cfg.email.username == "me@example.com"
    assert cfg.email.to == "you@example.com"
    assert cfg.email.use_tls is True


def test_save_email_settings_never_writes_password_to_config_file(tmp_path, monkeypatch):
    monkeypatch.setattr("whosathere.app.setup_wizard.set_email_password", lambda pw: None)
    cfg_path = tmp_path / "config.yaml"

    save_email_settings(
        "smtp.example.com",
        587,
        "me@example.com",
        "SUPER-SECRET-PASSWORD",
        "you@example.com",
        True,
        config_path=cfg_path,
    )

    assert "SUPER-SECRET-PASSWORD" not in cfg_path.read_text(encoding="utf-8")


class _FakeSMTP:
    """Minimal smtplib.SMTP stand-in shared by the send_test_email tests
    below -- no real network connection is ever attempted."""

    fail_message: str | None = None

    def __init__(self, host, port, timeout=None):
        pass

    def starttls(self):
        pass

    def login(self, user, password):
        if self.fail_message:
            raise Exception(self.fail_message)

    def send_message(self, msg):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_send_test_email_success(monkeypatch):
    monkeypatch.setattr("whosathere.notify.email.smtplib.SMTP", _FakeSMTP)
    cfg = EmailConfig(smtp_host="smtp.example.com", username="me@example.com", to="you@example.com")
    send_test_email(cfg, "pw")  # must not raise


def test_send_test_email_failure_never_leaks_password(monkeypatch):
    class FailingSMTP(_FakeSMTP):
        fail_message = "535 bad password SECRETPW"

    monkeypatch.setattr("whosathere.notify.email.smtplib.SMTP", FailingSMTP)
    cfg = EmailConfig(smtp_host="smtp.example.com", username="me@example.com", to="you@example.com")
    with pytest.raises(RuntimeError) as excinfo:
        send_test_email(cfg, "SECRETPW")
    assert "SECRETPW" not in str(excinfo.value)


def test_resolve_email_settings_uses_preset_for_known_provider():
    kwargs = resolve_email_settings("me@gmail.com", "app-password")
    assert kwargs == {
        "smtp_host": "smtp.gmail.com",
        "port": 587,
        "username": "me@gmail.com",
        "password": "app-password",
        "to": "me@gmail.com",
        "use_tls": True,
    }


def test_resolve_email_settings_preset_ignores_advanced_dict():
    """A known provider always wins over stale/leftover advanced fields."""
    kwargs = resolve_email_settings(
        "me@gmail.com",
        "app-password",
        advanced={"smtp_host": "smtp.stale.example", "port": 25, "use_tls": False},
    )
    assert kwargs["smtp_host"] == "smtp.gmail.com"
    assert kwargs["port"] == 587
    assert kwargs["use_tls"] is True


def test_resolve_email_settings_unknown_domain_uses_advanced():
    kwargs = resolve_email_settings(
        "me@company.com",
        "pw",
        advanced={"smtp_host": "smtp.company.com", "port": 465, "use_tls": False},
    )
    assert kwargs == {
        "smtp_host": "smtp.company.com",
        "port": 465,
        "username": "me@company.com",
        "password": "pw",
        "to": "me@company.com",
        "use_tls": False,
    }


def test_resolve_email_settings_unknown_domain_without_advanced_returns_none():
    assert resolve_email_settings("me@company.com", "pw") is None
    assert resolve_email_settings("me@company.com", "pw", advanced={}) is None


def test_resolve_email_settings_unknown_domain_incomplete_advanced_returns_none():
    assert (
        resolve_email_settings(
            "me@company.com", "pw", advanced={"smtp_host": "", "port": 465}
        )
        is None
    )
    assert (
        resolve_email_settings(
            "me@company.com", "pw", advanced={"smtp_host": "smtp.company.com", "port": None}
        )
        is None
    )


def test_resolve_email_settings_missing_email_or_password_returns_none():
    assert resolve_email_settings("", "pw") is None
    assert resolve_email_settings("me@gmail.com", "") is None
    assert resolve_email_settings("   ", "pw") is None


def test_resolve_email_settings_strips_email_whitespace():
    kwargs = resolve_email_settings("  me@gmail.com  ", "pw")
    assert kwargs["username"] == "me@gmail.com"
    assert kwargs["to"] == "me@gmail.com"


def test_setup_wizard_module_does_not_import_tkinter():
    """Importing the module must stay headless-safe; tkinter (and PIL/cv2 for
    the live preview) are only pulled in inside run_setup_wizard(), not at
    module load time. Runs in a subprocess for a clean sys.modules."""
    import subprocess
    import sys

    code = "import sys; import whosathere.app.setup_wizard; print('tkinter' in sys.modules)"
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "False"




def test_collector_paces_accepted_samples_with_min_interval():
    """Regression: the GUI scan used to accept all 8 shots from ~1s of video
    (burst of near-identical frames), which makes a weak matcher. With
    min_interval_s the collector only accepts one sample per interval."""
    t = {"now": 0.0}
    per_frame = [[unit(i)] for i in range(1, 11)]
    c = EnrollCollector(
        FakePipeline(per_frame), shots=3, min_interval_s=0.4, clock=lambda: t["now"]
    )
    frame = np.zeros((4, 4, 3), np.uint8)

    assert c.feed(frame) == 1        # first sample accepted at t=0
    assert c.feed(frame) == 1        # too soon -> rejected
    t["now"] = 0.39
    assert c.feed(frame) == 1        # still too soon
    t["now"] = 0.4
    assert c.feed(frame) == 2        # interval elapsed -> accepted
    t["now"] = 0.5
    assert c.feed(frame) == 2
    t["now"] = 0.8
    assert c.feed(frame) == 3
    assert c.done is True


def test_collector_default_has_no_pacing():
    """Default stays burst-friendly for existing callers/tests."""
    per_frame = [[unit(1)], [unit(2)]]
    c = EnrollCollector(FakePipeline(per_frame), shots=2)
    frame = np.zeros((4, 4, 3), np.uint8)
    assert c.feed(frame) == 1
    assert c.feed(frame) == 2


def test_pose_for_gives_bilingual_instruction_per_shot():
    from whosathere.app.setup_wizard import POSES, pose_for

    assert len(POSES) >= 8
    seen = {pose_for(i) for i in range(8)}
    assert len(seen) == 8  # each of the 8 shots gets a distinct instruction
    for i in range(8):
        assert "/" in pose_for(i)  # vietnamese / english


def test_pose_for_clamps_past_the_end():
    from whosathere.app.setup_wizard import POSES, pose_for

    assert pose_for(999) == POSES[-1]

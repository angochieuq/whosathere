import numpy as np
import pytest

from whosathere.app.setup_wizard import EnrollCollector, save_telegram_settings, send_test_telegram
from whosathere.config import load_config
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


def test_send_test_telegram_failure_never_leaks_token(httpx_mock):
    httpx_mock.add_response(
        url="https://api.telegram.org/botSECRETTOKEN/sendMessage", status_code=500
    )
    ok, msg = send_test_telegram("SECRETTOKEN", "42")
    assert ok is False
    assert "SECRETTOKEN" not in msg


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



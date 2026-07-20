import logging

from whosathere.app.logs import setup_file_logging


def test_setup_file_logging_writes_to_rotating_file(tmp_path):
    path = setup_file_logging(data_dir=tmp_path)
    log = logging.getLogger("whosathere.test.logs")
    log.info("hello from test")
    for h in logging.getLogger().handlers:
        h.flush()
    assert path.exists()
    assert "hello from test" in path.read_text(encoding="utf-8")


def test_setup_file_logging_is_idempotent(tmp_path):
    setup_file_logging(data_dir=tmp_path)
    setup_file_logging(data_dir=tmp_path)
    root = logging.getLogger()
    ours = [
        h
        for h in root.handlers
        if getattr(h, "baseFilename", "").startswith(str(tmp_path))
    ]
    assert len(ours) == 1


def test_policy_transitions_are_logged(tmp_path, caplog):
    from whosathere.config import Config
    from whosathere.policy.engine import PolicyEngine

    engine = PolicyEngine(Config())
    with caplog.at_level(logging.INFO, logger="whosathere.policy.engine"):
        engine.on_lock()
    assert any("ARMED" in r.message for r in caplog.records)

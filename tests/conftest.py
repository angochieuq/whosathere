import logging

import pytest


@pytest.fixture(autouse=True)
def _no_real_file_logging(monkeypatch, tmp_path):
    """Keep the test suite out of the user's real log file.

    cmd_run attaches a rotating handler at %LOCALAPPDATA%\\WhoSatHere\\logs;
    without this fixture, any test that reaches cmd_run attaches that handler
    to the ROOT logger for the rest of the pytest process, and every later
    test's log lines (simulated failures, fake tokens) get appended to the
    real log on the developer's machine.
    """
    import whosathere.app.logs as logs_mod

    real = logs_mod.setup_file_logging
    monkeypatch.setattr(
        logs_mod, "setup_file_logging", lambda data_dir=None: real(data_dir=tmp_path)
    )
    yield
    root = logging.getLogger()
    for h in list(root.handlers):
        if str(getattr(h, "baseFilename", "")).startswith(str(tmp_path)):
            root.removeHandler(h)
            h.close()

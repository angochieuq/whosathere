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

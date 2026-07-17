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

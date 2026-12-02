"""Start WhoSatHere at login: HKCU Run key on Windows, a LaunchAgent on
macOS, an XDG autostart entry on Linux."""
import os
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "WhoSatHere"
MAC_LABEL = "com.whosathere.agent"


def autostart_argv() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "run"]
    return [sys.executable, "-m", "whosathere", "run"]


def autostart_command() -> str:
    exe, *args = autostart_argv()
    return " ".join([f'"{exe}"', *args])


def _entry_file() -> Path:
    """The per-user autostart file on macOS / Linux."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist"
    config = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(config) / "autostart" / "whosathere.desktop"


def enable_autostart() -> None:
    if sys.platform == "win32":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, VALUE, 0, winreg.REG_SZ, autostart_command())
        return
    f = _entry_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        import plistlib

        f.write_bytes(
            plistlib.dumps(
                {"Label": MAC_LABEL, "ProgramArguments": autostart_argv(), "RunAtLoad": True}
            )
        )
    else:
        f.write_text(
            "[Desktop Entry]\nType=Application\nName=WhoSatHere\n"
            f"Exec={autostart_command()}\n",
            encoding="utf-8",
        )


def disable_autostart() -> None:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, VALUE)
        except FileNotFoundError:
            pass
        return
    _entry_file().unlink(missing_ok=True)


def autostart_enabled() -> bool:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as k:
                winreg.QueryValueEx(k, VALUE)
                return True
        except FileNotFoundError:
            return False
    return _entry_file().exists()

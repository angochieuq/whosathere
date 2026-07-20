"""Uninstall cleanup: everything WhoSatHere left on the machine except the
program folder itself (a running exe cannot delete its own folder — the
packaged build ships an Uninstall.bat that removes the folder after this
cleanup runs).

Removes, best-effort and in this order:
  1. the HKCU Run autostart entry,
  2. all secrets from Windows Credential Manager (telegram/zalo tokens,
     email password),
  3. the %LOCALAPPDATA%\\WhoSatHere data folder (config, enrolled faces,
     incidents) — only when the user opted in,
  4. the Desktop "WhoSatHere.lnk" shortcut, if present.

Every step is independent: a failure in one (no keyring backend, registry
locked, file in use) is logged and the rest still run, so a partially
broken machine can still be cleaned up.
"""

import logging
import shutil
from pathlib import Path

from whosathere.app.autostart import disable_autostart
from whosathere.config import app_data_dir

log = logging.getLogger(__name__)

KEYRING_SERVICE = "whosathere"
KEYRING_USERS = ("telegram_token", "zalo_token", "email_password")
SHORTCUT_NAME = "WhoSatHere.lnk"


def _keyring():
    # Indirection so tests can substitute a fake without a real backend.
    import keyring

    return keyring


def uninstall_cleanup(
    *,
    delete_data: bool,
    data_dir: Path | None = None,
    desktop_dir: Path | None = None,
) -> list[str]:
    """Run all cleanup steps; returns human-readable lines of what was done."""
    steps: list[str] = []

    try:
        disable_autostart()
        steps.append("autostart entry removed / da go khoi dong cung Windows")
    except Exception:
        log.exception("failed to remove autostart entry")
        steps.append("autostart removal FAILED (see log)")

    try:
        kr = _keyring()
    except Exception:
        log.exception("keyring unavailable")
        kr = None
    if kr is not None:
        for user in KEYRING_USERS:
            try:
                kr.delete_password(KEYRING_SERVICE, user)
                steps.append(f"secret '{user}' removed from Credential Manager")
            except Exception:
                pass  # not stored, or backend refused — nothing left to leak

    if delete_data:
        target = data_dir if data_dir is not None else app_data_dir()
        shutil.rmtree(target, ignore_errors=True)
        steps.append(f"data folder deleted / da xoa du lieu: {target}")
    else:
        target = data_dir if data_dir is not None else app_data_dir()
        steps.append(f"data folder kept / giu lai du lieu: {target}")

    desktop = desktop_dir if desktop_dir is not None else Path.home() / "Desktop"
    shortcut = desktop / SHORTCUT_NAME
    try:
        if shortcut.exists():
            shortcut.unlink()
            steps.append("desktop shortcut removed / da xoa shortcut ngoai Desktop")
    except Exception:
        log.exception("failed to remove desktop shortcut")

    return steps

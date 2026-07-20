import logging
import threading

import pystray

from whosathere.app.trayicon import state_icon

log = logging.getLogger(__name__)

# Guards against opening two faces-manager windows at once (a second click
# while the dialog is already up is a no-op instead of spawning another Tk
# root from a background thread).
_faces_manager_lock = threading.Lock()
_faces_manager_open = False


def _icon_image(armed: bool, camera_ok: bool = True):
    return state_icon(armed=armed, camera_ok=camera_ok)


class Tray:
    def __init__(self, agent, incidents_dir, on_quit, reload_faces=None):
        self._agent = agent
        self._incidents_dir = incidents_dir
        self._on_quit = on_quit
        self._reload_faces = reload_faces
        self._icon = pystray.Icon(
            "whosathere",
            _icon_image(False),
            "WhoSatHere",
            menu=pystray.Menu(
                pystray.MenuItem("Arm now / Bật canh", lambda: self._agent.arm()),
                pystray.MenuItem("Disarm / Tắt canh", lambda: self._agent.disarm()),
                pystray.MenuItem("Open incidents / Mở log", self._open_incidents),
                pystray.MenuItem("Manage faces / Quản lý khuôn mặt", self._manage_faces),
                pystray.MenuItem(
                    "Start with Windows / Khởi động cùng Windows",
                    self._toggle_autostart,
                    checked=lambda item: self._autostart_enabled(),
                ),
                pystray.MenuItem("Quit / Thoát", self._quit),
            ),
        )

    def _open_incidents(self):
        import os

        os.startfile(self._incidents_dir)  # noqa: S606 - local dir, user action

    def _manage_faces(self):
        global _faces_manager_open
        with _faces_manager_lock:
            if _faces_manager_open:
                return
            _faces_manager_open = True
        threading.Thread(
            target=self._run_faces_manager, daemon=True, name="faces-manager"
        ).start()

    def _run_faces_manager(self):
        global _faces_manager_open
        try:
            from whosathere.app.faces_gui import run_faces_manager

            run_faces_manager(on_change=self._reload_faces)
        except Exception:
            log.exception("faces manager failed")
        finally:
            with _faces_manager_lock:
                _faces_manager_open = False

    def _autostart_enabled(self) -> bool:
        try:
            import sys

            if sys.platform != "win32":
                return False
            import winreg

            from whosathere.app.autostart import RUN_KEY, VALUE

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as k:
                    winreg.QueryValueEx(k, VALUE)
                    return True
            except FileNotFoundError:
                return False
        except Exception:
            log.exception("failed to read autostart registry state")
            return False

    def _toggle_autostart(self):
        try:
            from whosathere.app.autostart import disable_autostart, enable_autostart

            if self._autostart_enabled():
                disable_autostart()
            else:
                enable_autostart()
        except Exception:
            log.exception("failed to toggle autostart")

    def _quit(self):
        self._icon.stop()
        self._on_quit()

    def refresh(self, armed: bool, camera_ok: bool = True):
        self._icon.icon = _icon_image(armed, camera_ok)
        if not camera_ok:
            title = "WhoSatHere — camera lỗi / camera unavailable"
        elif armed:
            title = "WhoSatHere — ĐANG CANH (REC) / armed"
        else:
            title = "WhoSatHere — đang nghỉ / disarmed"
        self._icon.title = title

    def run_detached(self):
        threading.Thread(target=self._icon.run, daemon=True, name="tray").start()

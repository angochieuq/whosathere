import logging
import subprocess
import sys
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
    def __init__(self, agent, incidents_dir, on_quit, reload_faces=None, reload_settings=None):
        self._agent = agent
        self._incidents_dir = incidents_dir
        self._on_quit = on_quit
        self._reload_faces = reload_faces
        self._reload_settings = reload_settings
        self._settings_lock = threading.Lock()
        self._icon = pystray.Icon(
            "whosathere",
            _icon_image(False),
            "WhoSatHere",
            menu=pystray.Menu(
                pystray.MenuItem("Arm now / Bật canh", self._arm),
                pystray.MenuItem(
                    "Arm & lock / Bật canh + khoá máy", self._arm_and_lock
                ),
                pystray.MenuItem("Disarm / Tắt canh", self._disarm),
                pystray.MenuItem("Open incidents / Mở log", self._open_incidents),
                pystray.MenuItem("Manage faces / Quản lý khuôn mặt", self._manage_faces),
                pystray.MenuItem("Settings / Cài đặt", self._settings),
                pystray.MenuItem(
                    "Start with Windows / Khởi động cùng Windows"
                    if sys.platform == "win32"
                    else "Start at login / Khởi động cùng máy",
                    self._toggle_autostart,
                    checked=lambda item: self._autostart_enabled(),
                ),
                pystray.MenuItem("Quit / Thoát", self._quit),
            ),
        )

    def _arm(self):
        self._agent.arm()
        # Update the icon immediately -- waiting for the next 1.5s agent tick
        # made the click feel laggy.
        self.refresh(True, self._agent.camera_ok)

    def _disarm(self):
        self._agent.disarm()
        self.refresh(False, self._agent.camera_ok)

    def _arm_and_lock(self):
        """Arm, then lock the workstation (same as arming and pressing Win+L).
        Note Win+L alone is enough when arm_on_lock is on -- this item is for
        one-click convenience."""
        self._arm()
        try:
            if sys.platform == "win32":
                import ctypes

                ctypes.windll.user32.LockWorkStation()
            elif sys.platform == "darwin":
                # Sleeps the display; that locks only if macOS is set to
                # require the password immediately after sleep.
                subprocess.run(["pmset", "displaysleepnow"], check=True)
            else:
                subprocess.run(["loginctl", "lock-session"], check=True)
        except Exception:
            log.exception("failed to lock workstation")

    def _open_incidents(self):
        if sys.platform == "win32":
            import os

            os.startfile(self._incidents_dir)  # noqa: S606 - local dir, user action
        else:
            opener = "open" if sys.platform == "darwin" else "xdg-open"
            subprocess.Popen([opener, str(self._incidents_dir)])

    def _manage_faces(self):
        global _faces_manager_open
        with _faces_manager_lock:
            if _faces_manager_open:
                return
            _faces_manager_open = True
        threading.Thread(
            target=self._run_faces_manager, daemon=True, name="faces-manager"
        ).start()

    def _settings(self):
        threading.Thread(target=self._run_settings, daemon=True, name="settings").start()

    def _run_settings(self):
        if not self._settings_lock.acquire(blocking=False):
            return  # dialog already open
        try:
            if sys.platform == "darwin":
                # GUI only on the main thread on macOS (owned by the tray).
                from whosathere.app.autostart import autostart_argv

                subprocess.run([*autostart_argv()[:-1], "settings"])
                if self._reload_settings:
                    self._reload_settings()
                return
            from whosathere.app.settings_gui import run_settings

            run_settings(on_change=self._reload_settings)
        except Exception:
            log.exception("settings dialog failed")
        finally:
            self._settings_lock.release()

    def _run_faces_manager(self):
        global _faces_manager_open
        try:
            if sys.platform == "darwin":
                # AppKit allows GUI only on the main thread, which the tray
                # owns on macOS, so the Tk dialog gets its own process.
                from whosathere.app.autostart import autostart_argv

                subprocess.run([*autostart_argv()[:-1], "faces", "manage"])
                if self._reload_faces:
                    self._reload_faces()
                return
            from whosathere.app.faces_gui import run_faces_manager

            run_faces_manager(on_change=self._reload_faces)
        except Exception:
            log.exception("faces manager failed")
        finally:
            with _faces_manager_lock:
                _faces_manager_open = False

    def _autostart_enabled(self) -> bool:
        try:
            from whosathere.app.autostart import autostart_enabled

            return autostart_enabled()
        except Exception:
            log.exception("failed to read autostart state")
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
        # Skip the shell round-trip entirely when nothing changed; reassigning
        # the icon every 1.5s tick caused visible tray jank.
        state = (armed, camera_ok)
        if getattr(self, "_last_state", None) == state:
            return
        self._last_state = state
        self._icon.icon = _icon_image(armed, camera_ok)
        if not camera_ok:
            title = "WhoSatHere — camera lỗi / camera unavailable"
        elif armed:
            title = "WhoSatHere — ĐANG CANH (REC) / armed"
        else:
            title = "WhoSatHere — đang nghỉ / disarmed"
        self._icon.title = title

    def run(self):
        """Blocking; macOS requires the tray's event loop on the main thread."""
        self._icon.run()

    def run_detached(self):
        threading.Thread(target=self._icon.run, daemon=True, name="tray").start()

import logging
import threading

WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
WM_WTSSESSION_CHANGE = 0x02B1
NOTIFY_FOR_THIS_SESSION = 0

_WINDOW_CLASS_NAME = "WhoSatHereTrigger"

logger = logging.getLogger(__name__)


def decode_wts_event(wparam: int) -> str | None:
    if wparam == WTS_SESSION_LOCK:
        return "lock"
    if wparam == WTS_SESSION_UNLOCK:
        return "unlock"
    return None


class WindowsSessionTrigger:
    """Hidden message-only window that receives WTS session change events."""

    def __init__(self):
        self._thread: threading.Thread | None = None
        self._hwnd = None
        self._ready = threading.Event()
        self.error: Exception | None = None

    def start(self, on_lock, on_unlock) -> None:
        self._ready.clear()
        self.error = None

        def pump():
            import win32api
            import win32con
            import win32gui
            import win32ts

            def wndproc(hwnd, msg, wparam, lparam):
                if msg == WM_WTSSESSION_CHANGE:
                    kind = decode_wts_event(wparam)
                    try:
                        if kind == "lock":
                            on_lock()
                        elif kind == "unlock":
                            on_unlock()
                    except Exception:
                        logger.exception(
                            "Unhandled exception in WTS session callback (%s)", kind
                        )
                    return 0
                if msg == win32con.WM_DESTROY:
                    if notification_registered:
                        try:
                            win32ts.WTSUnRegisterSessionNotification(hwnd)
                        except Exception:
                            logger.exception(
                                "Failed to unregister WTS session notification"
                            )
                    win32gui.PostQuitMessage(0)
                    return 0
                return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

            hwnd = None
            notification_registered = False
            class_atom = None
            wc = None
            try:
                # Setup portion: registering the window class and the WTS
                # session-notification hook. If anything here fails (e.g. no
                # desktop session, WTS API unavailable), the whole product
                # otherwise dies silently with no lock/unlock detection ever
                # firing. Surface it instead of letting the thread die mute.
                wc = win32gui.WNDCLASS()
                wc.lpszClassName = _WINDOW_CLASS_NAME
                wc.hInstance = win32api.GetModuleHandle(None)
                wc.lpfnWndProc = wndproc
                try:
                    class_atom = win32gui.RegisterClass(wc)
                except win32gui.error:
                    # Class already registered (e.g. leftover from an unclean
                    # previous shutdown). Reuse it by name instead of failing.
                    class_atom = _WINDOW_CLASS_NAME

                hwnd = win32gui.CreateWindow(
                    class_atom, "whosathere", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None
                )
                self._hwnd = hwnd
                win32ts.WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION)
                notification_registered = True
            except Exception as e:
                self.error = e
                logger.error("session trigger failed: %s", e)
                # Best-effort cleanup of whatever partially succeeded before
                # the failure (e.g. CreateWindow succeeded but
                # WTSRegisterSessionNotification failed).
                if hwnd is not None:
                    try:
                        win32gui.DestroyWindow(hwnd)
                    except Exception:
                        logger.exception("Failed to destroy trigger window during setup failure")
                if class_atom is not None and wc is not None:
                    try:
                        win32gui.UnregisterClass(class_atom, wc.hInstance)
                    except Exception:
                        logger.exception("Failed to unregister trigger window class during setup failure")
                self._hwnd = None
                self._ready.set()
                return

            try:
                self._ready.set()
                win32gui.PumpMessages()
            finally:
                # Fallback: unregister notification only if window still exists.
                # Primary unregistration happens in WM_DESTROY handler above.
                if notification_registered and hwnd is not None:
                    try:
                        if win32gui.IsWindow(hwnd):
                            win32ts.WTSUnRegisterSessionNotification(hwnd)
                    except Exception:
                        logger.exception(
                            "Failed to unregister WTS session notification (fallback)"
                        )
                if hwnd is not None:
                    try:
                        if win32gui.IsWindow(hwnd):
                            win32gui.DestroyWindow(hwnd)
                    except Exception:
                        logger.exception("Failed to destroy trigger window")
                try:
                    win32gui.UnregisterClass(class_atom, wc.hInstance)
                except Exception:
                    logger.exception("Failed to unregister trigger window class")
                self._hwnd = None
                # In case something above failed before signaling readiness,
                # unblock any stop() that is waiting on it.
                self._ready.set()

        self._thread = threading.Thread(target=pump, daemon=True, name="wts-trigger")
        self._thread.start()
        if not self._ready.wait(timeout=5):
            logger.warning("Timeout waiting for trigger window to become ready")
        if self.error:
            logger.error("session trigger failed to start: %s", self.error)

    def stop(self) -> None:
        if self._thread is None:
            return

        # start() sets _hwnd inside the pump thread; without waiting here a
        # stop() called immediately after start() would see _hwnd is None
        # and silently no-op, leaving the pump running forever.
        if not self._ready.wait(timeout=5):
            logger.warning("Timeout waiting for trigger window to become ready")

        hwnd = self._hwnd
        if hwnd:
            import win32con
            import win32gui

            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)

        self._thread.join(timeout=5)

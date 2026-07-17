import threading

WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
WM_WTSSESSION_CHANGE = 0x02B1
NOTIFY_FOR_THIS_SESSION = 0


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

    def start(self, on_lock, on_unlock) -> None:
        def pump():
            import win32api
            import win32con
            import win32gui
            import win32ts

            def wndproc(hwnd, msg, wparam, lparam):
                if msg == WM_WTSSESSION_CHANGE:
                    kind = decode_wts_event(wparam)
                    if kind == "lock":
                        on_lock()
                    elif kind == "unlock":
                        on_unlock()
                return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

            wc = win32gui.WNDCLASS()
            wc.lpszClassName = "WhoSatHereTrigger"
            wc.hInstance = win32api.GetModuleHandle(None)
            wc.lpfnWndProc = wndproc
            atom = win32gui.RegisterClass(wc)
            self._hwnd = win32gui.CreateWindow(
                atom, "whosathere", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None
            )
            win32ts.WTSRegisterSessionNotification(self._hwnd, NOTIFY_FOR_THIS_SESSION)
            win32gui.PumpMessages()

        self._thread = threading.Thread(target=pump, daemon=True, name="wts-trigger")
        self._thread.start()

    def stop(self) -> None:
        if self._hwnd:
            import win32gui

            win32gui.PostMessage(self._hwnd, 0x0012, 0, 0)  # WM_QUIT via PostQuitMessage path

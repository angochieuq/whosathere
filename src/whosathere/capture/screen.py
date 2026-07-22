import io
import sys


class ScreenshotError(Exception):
    pass


def grab_screenshot() -> bytes:
    try:
        import mss
        from PIL import Image

        with mss.MSS() as sct:
            shot = sct.grab(sct.monitors[1])
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
            buf = io.BytesIO()
            # JPEG, not PNG: a full-screen PNG runs 1-5MB against ~300KB at
            # q85, and screenshots dominate the disk cost of a long incident.
            # Text stays readable at q85.
            img.save(buf, format="JPEG", quality=85)
            return buf.getvalue()
    except Exception as e:  # locked secure desktop, no display, etc.
        raise ScreenshotError(str(e)) from e


def active_window_title() -> str:
    if sys.platform != "win32":
        return ""
    try:
        import win32gui

        return win32gui.GetWindowText(win32gui.GetForegroundWindow())
    except Exception:
        return ""

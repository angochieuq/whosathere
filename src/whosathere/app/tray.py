import threading

import pystray
from PIL import Image, ImageDraw


def _icon_image(armed: bool) -> Image.Image:
    img = Image.new("RGB", (64, 64), (30, 30, 30))
    d = ImageDraw.Draw(img)
    d.ellipse((12, 12, 52, 52), fill=(220, 60, 60) if armed else (90, 200, 90))
    return img


class Tray:
    def __init__(self, agent, incidents_dir, on_quit):
        self._agent = agent
        self._incidents_dir = incidents_dir
        self._on_quit = on_quit
        self._icon = pystray.Icon(
            "whosathere",
            _icon_image(False),
            "WhoSatHere",
            menu=pystray.Menu(
                pystray.MenuItem("Arm now / Bật canh", lambda: self._agent.arm()),
                pystray.MenuItem("Disarm / Tắt canh", lambda: self._agent.disarm()),
                pystray.MenuItem("Open incidents / Mở log", self._open_incidents),
                pystray.MenuItem("Quit / Thoát", self._quit),
            ),
        )

    def _open_incidents(self):
        import os

        os.startfile(self._incidents_dir)  # noqa: S606 - local dir, user action

    def _quit(self):
        self._icon.stop()
        self._on_quit()

    def refresh(self, armed: bool):
        self._icon.icon = _icon_image(armed)

    def run_detached(self):
        threading.Thread(target=self._icon.run, daemon=True, name="tray").start()

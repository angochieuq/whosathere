"""Render the WhoSatHere "peek-a-boo" logo and save a multi-size .ico.

The actual drawing lives in whosathere.app.trayicon.draw_logo (shared with
the runtime tray icon) so the .ico and the tray can never drift apart.

Run: .venv/Scripts/python packaging/make_icon.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from whosathere.app.trayicon import draw_logo  # noqa: E402

OUT_PATH = Path(__file__).resolve().parent.parent / "assets" / "logo.ico"
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]


def main() -> None:
    img = draw_logo()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, format="ICO", sizes=[(s, s) for s in ICO_SIZES])
    print(f"wrote {OUT_PATH}")


if __name__ == "__main__":
    main()

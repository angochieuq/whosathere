"""Render the WhoSatHere "peek-a-boo" logo with PIL primitives and save a
multi-size .ico. No SVG rasterizer is installed in this environment, so the
assets/logo.svg geometry is redrawn by hand (scaled from the 200-viewBox to
256, factor 1.28).

Run: .venv/Scripts/python packaging/make_icon.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 256
OUT_PATH = Path(__file__).resolve().parent.parent / "assets" / "logo.ico"
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]


def draw_logo() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # base rounded-rect background
    d.rounded_rectangle((0, 0, SIZE - 1, SIZE - 1), radius=56, fill="#0f172a")

    # eyes (drawn before the lid, since they "peek" from behind it)
    for cx, cy in ((92, 124), (164, 124)):
        r = 20.5
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#ffffff")
    for cx, cy in ((86, 128), (157, 128)):
        r = 9
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#0f172a")
    for cx, cy in ((89, 125), (161, 125)):
        r = 2.5
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#ffffff")

    # laptop lid
    d.rounded_rectangle((36, 136, 220, 210), radius=11, fill="#1e293b", outline="#3b4a63", width=4)

    # webcam + REC light
    d.ellipse((128 - 6, 151 - 6, 128 + 6, 151 + 6), fill="#475569")
    d.ellipse((128 - 2.3, 151 - 2.3, 128 + 2.3, 151 + 2.3), fill="#0ea5e9")
    d.ellipse((205 - 5, 151 - 5, 205 + 5, 151 + 5), fill="#ef4444")

    # fingers gripping the lid edge
    for box in (
        (59, 127, 70, 147),
        (74, 123, 86, 147),
        (170, 123, 182, 147),
        (186, 127, 197, 147),
    ):
        d.rounded_rectangle(box, radius=5, fill="#34d399")

    # base
    d.rounded_rectangle((49, 212, 207, 224), radius=5, fill="#16213a")

    return img


def main() -> None:
    img = draw_logo()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, format="ICO", sizes=[(s, s) for s in ICO_SIZES])
    print(f"wrote {OUT_PATH}")


if __name__ == "__main__":
    main()

"""Tray icon images: the WhoSatHere logo with a status badge.

The logo geometry mirrors assets/logo.svg, redrawn with PIL primitives (the
same drawing packaging/make_icon.py uses for the .ico) because no SVG
rasterizer ships with the app. The tray shows this logo at all times so the
icon is recognizably WhoSatHere; the bottom-right badge tells the state at a
glance:

  armed        -> red REC dot (white ring, like a recording light)
  disarmed     -> green dot
  camera issue -> yellow dot (regardless of armed state)
"""

from functools import lru_cache

from PIL import Image, ImageDraw

SIZE = 256  # draw at high res, downscale to the tray's 64px for clean edges
TRAY_SIZE = 64
# Where tests probe the badge color, in TRAY_SIZE coordinates (badge center).
BADGE_PROBE = (52, 52)

RED = (239, 68, 68)
GREEN = (52, 199, 89)
YELLOW = (245, 185, 40)


def draw_logo(size: int = SIZE) -> Image.Image:
    """The 'peek-a-boo' monster logo on its dark navy rounded square."""
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    d.rounded_rectangle((0, 0, SIZE - 1, SIZE - 1), radius=56, fill="#0f172a")

    # eyes peeking over the lid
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

    if size != SIZE:
        img = img.resize((size, size), Image.LANCZOS)
    return img


@lru_cache(maxsize=8)
def state_icon(*, armed: bool, camera_ok: bool = True) -> Image.Image:
    """Logo + status badge, sized for the system tray. Cached: there are only
    a handful of states and redrawing the 256px logo every 1.5s refresh tick
    was wasted work."""
    img = draw_logo(SIZE)
    d = ImageDraw.Draw(img)

    if not camera_ok:
        color = YELLOW
    elif armed:
        color = RED
    else:
        color = GREEN

    # Badge bottom-right, scaled so its center lands on BADGE_PROBE at 64px.
    scale = SIZE / TRAY_SIZE
    cx, cy = BADGE_PROBE[0] * scale, BADGE_PROBE[1] * scale
    r_ring = 11.5 * scale
    r_dot = 8.5 * scale
    d.ellipse((cx - r_ring, cy - r_ring, cx + r_ring, cy + r_ring), fill="#ffffff")
    d.ellipse((cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot), fill=color)

    return img.resize((TRAY_SIZE, TRAY_SIZE), Image.LANCZOS)

from whosathere.app.trayicon import BADGE_PROBE, state_icon


def badge_pixel(img):
    return img.convert("RGB").getpixel(BADGE_PROBE)


def test_state_icons_are_64px_rgba():
    for armed in (True, False):
        for cam in (True, False):
            img = state_icon(armed=armed, camera_ok=cam)
            assert img.size == (64, 64)


def test_armed_badge_is_red_disarmed_green_camera_issue_yellow():
    r_armed, g_armed, b_armed = badge_pixel(state_icon(armed=True, camera_ok=True))
    r_ok, g_ok, b_ok = badge_pixel(state_icon(armed=False, camera_ok=True))
    r_cam, g_cam, b_cam = badge_pixel(state_icon(armed=True, camera_ok=False))

    assert r_armed > 180 and g_armed < 120  # red REC dot
    assert g_ok > 140 and r_ok < 140       # green
    assert r_cam > 180 and g_cam > 120     # yellow-ish warning


def test_icon_is_logo_not_plain_circle():
    """The tray icon must carry the app logo (dark navy rounded square with
    the green monster), not the old flat colored circle: the darker navy
    background must be present outside the badge."""
    img = state_icon(armed=False, camera_ok=True).convert("RGB")
    r, g, b = img.getpixel((32, 8))  # top-center: logo background area
    assert b > r  # navy background, not the old gray (30,30,30)


def test_state_icon_is_cached():
    """Redrawing the logo every 1.5s refresh tick caused tray jank; the same
    state must return the identical cached image object."""
    a = state_icon(armed=True, camera_ok=True)
    b = state_icon(armed=True, camera_ok=True)
    assert a is b

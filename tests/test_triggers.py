from whosathere.triggers.windows import WTS_SESSION_LOCK, WTS_SESSION_UNLOCK, decode_wts_event


def test_decode_lock():
    assert decode_wts_event(WTS_SESSION_LOCK) == "lock"


def test_decode_unlock():
    assert decode_wts_event(WTS_SESSION_UNLOCK) == "unlock"


def test_decode_other_is_none():
    assert decode_wts_event(0x1) is None

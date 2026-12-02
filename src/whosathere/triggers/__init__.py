import sys


def make_session_trigger():
    if sys.platform == "win32":
        from whosathere.triggers.windows import WindowsSessionTrigger

        return WindowsSessionTrigger()
    from whosathere.triggers.polling import PollingSessionTrigger

    return PollingSessionTrigger()

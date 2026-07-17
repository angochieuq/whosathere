"""Windows single-instance guard via a named mutex."""
import sys

MUTEX_NAME = "Global\\WhoSatHere_SingleInstance_Mutex"


class SingleInstance:
    def __init__(self, name: str = MUTEX_NAME):
        self._name = name
        self._handle = None
        self.already_running = False

    def acquire(self) -> bool:
        """Return True if this is the first/only instance, False if another holds it."""
        if sys.platform != "win32":
            return True  # no-op off-Windows (tests/CI)
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        ERROR_ALREADY_EXISTS = 183
        self._handle = kernel32.CreateMutexW(None, wintypes.BOOL(True), self._name)
        if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            self.already_running = True
            return False
        return True

    def release(self) -> None:
        if self._handle is not None:
            import ctypes
            ctypes.windll.kernel32.CloseHandle(self._handle)
            self._handle = None

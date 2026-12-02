"""Single-instance guard: a named mutex on Windows, a locked file elsewhere."""
import os
import sys
import tempfile

MUTEX_NAME = "Global\\WhoSatHere_SingleInstance_Mutex"


class SingleInstance:
    def __init__(self, name: str = MUTEX_NAME):
        self._name = name
        self._handle = None
        self._file = None
        self.already_running = False

    def acquire(self) -> bool:
        """Return True if this is the first/only instance, False if another holds it."""
        if sys.platform != "win32":
            return self._acquire_file_lock()
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        ERROR_ALREADY_EXISTS = 183
        self._handle = kernel32.CreateMutexW(None, wintypes.BOOL(True), self._name)
        if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            self.already_running = True
            return False
        return True

    def _acquire_file_lock(self) -> bool:
        try:
            import fcntl
        except ImportError:  # not a POSIX system: nothing to lock with
            return True
        safe = "".join(c if c.isalnum() else "_" for c in self._name)
        path = os.path.join(tempfile.gettempdir(), f"{safe}-{os.getuid()}.lock")
        self._file = open(path, "w")  # noqa: SIM115 - held for the process lifetime
        try:
            fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._file.close()
            self._file = None
            self.already_running = True
            return False
        return True

    def release(self) -> None:
        if self._handle is not None:
            import ctypes

            ctypes.windll.kernel32.CloseHandle(self._handle)
            self._handle = None
        if self._file is not None:
            self._file.close()  # closing drops the flock
            self._file = None

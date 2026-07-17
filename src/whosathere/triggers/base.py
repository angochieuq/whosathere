from typing import Callable, Protocol


class SessionTrigger(Protocol):
    def start(self, on_lock: Callable[[], None], on_unlock: Callable[[], None]) -> None: ...

    def stop(self) -> None: ...

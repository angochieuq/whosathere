import time
from dataclasses import dataclass
from typing import Protocol


@dataclass
class Alert:
    title: str
    body: str
    photo_jpeg: bytes | None


class Notifier(Protocol):
    name: str

    def send(self, alert: Alert) -> None: ...


class Dispatcher:
    def __init__(self, notifiers: list[Notifier], retries: int = 3, delay_s: float = 2.0):
        self._notifiers = notifiers
        self._retries = retries
        self._delay = delay_s

    def dispatch(self, alert: Alert) -> dict[str, bool]:
        results: dict[str, bool] = {}
        for n in self._notifiers:
            ok = False
            for attempt in range(self._retries):
                try:
                    n.send(alert)
                    ok = True
                    break
                except Exception:
                    if attempt < self._retries - 1:
                        time.sleep(self._delay)
            results[n.name] = ok
        return results

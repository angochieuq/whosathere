from pathlib import Path

import numpy as np


class NoOwnersError(Exception):
    pass


class OwnerStore:
    def __init__(self, path: Path):
        self._path = path

    def _read(self) -> dict[str, np.ndarray]:
        if not self._path.exists():
            return {}
        with np.load(self._path) as z:
            return {k: z[k] for k in z.files}

    def save(self, name: str, embeddings: list[np.ndarray]) -> None:
        data = self._read()
        new = np.stack(embeddings).astype(np.float32)
        data[name] = np.vstack([data[name], new]) if name in data else new
        self._path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(self._path, **data)

    def load_all(self) -> np.ndarray:
        data = self._read()
        if not data:
            raise NoOwnersError("no enrolled owners - run: whosathere enroll")
        return np.vstack(list(data.values()))

    def names(self) -> list[str]:
        return list(self._read().keys())

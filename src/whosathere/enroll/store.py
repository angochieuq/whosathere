import os
from pathlib import Path

import numpy as np


class NoOwnersError(Exception):
    pass


class OwnerStore:
    def __init__(self, path: Path):
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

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
        tmp = self._path.with_name(self._path.name + ".tmp")
        with open(tmp, "wb") as f:
            np.savez(f, **data)  # file handle keeps savez from appending .npz to the name
        os.replace(tmp, self._path)

    def load_all(self) -> np.ndarray:
        data = self._read()
        if not data:
            raise NoOwnersError("no enrolled owners - run: whosathere enroll")
        return np.vstack(list(data.values()))

    def names(self) -> list[str]:
        return list(self._read().keys())

    def counts(self) -> dict[str, int]:
        """Sample count per enrolled name (cheap: just len() on already-loaded arrays)."""
        return {k: len(v) for k, v in self._read().items()}

    def remove(self, name: str) -> bool:
        """Remove all samples for `name`. Returns True if it existed.

        Atomic rewrite (same tmp+os.replace pattern as save()). Removing the
        last name leaves an empty/absent store, so a subsequent load_all()
        raises NoOwnersError again, same as a freshly-installed machine.
        """
        data = self._read()
        if name not in data:
            return False
        del data[name]
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_name(self._path.name + ".tmp")
        with open(tmp, "wb") as f:
            np.savez(f, **data)  # file handle keeps savez from appending .npz to the name
        os.replace(tmp, self._path)
        return True

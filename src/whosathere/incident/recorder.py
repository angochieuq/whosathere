import json
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Incident:
    def __init__(self, dir: Path, mode: str, on_close: "Optional[Callable[[Incident], None]]" = None):
        self.dir = dir
        self.id = dir.name
        self.dir.mkdir(parents=True, exist_ok=True)
        self._seq = 0
        self._on_close = on_close
        self._log_lock = threading.Lock()
        self.log("incident_start", mode=mode)

    def _next(self, prefix: str, ext: str) -> Path:
        self._seq += 1
        return self.dir / f"{prefix}_{self._seq:04d}{ext}"

    def add_webcam(self, frame_bgr: np.ndarray) -> Path:
        p = self._next("webcam", ".jpg")
        ok = cv2.imwrite(str(p), frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 85])
        self.log("webcam_photo" if ok else "webcam_write_failed", file=p.name)
        return p

    def add_screenshot(self, jpeg: bytes) -> Path:
        p = self._next("screen", ".jpg")
        p.write_bytes(jpeg)
        self.log("screenshot", file=p.name)
        return p

    def log(self, event: str, **fields) -> None:
        line = {"ts": _now(), "event": event, **fields}
        with self._log_lock, (self.dir / "timeline.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")

    def close(self) -> None:
        self.log("incident_end")
        if self._on_close:
            self._on_close(self)


class IncidentRecorder:
    def __init__(self, root: Path, quota_mb: int):
        self._root = root
        self._quota = quota_mb * 1024 * 1024
        self._root.mkdir(parents=True, exist_ok=True)
        self._active: "set[Path]" = set()

    def start(self, mode: str) -> Incident:
        # Microseconds, not just seconds: enforce_quota() decides what to delete by
        # sorting on this name, so the name has to order incidents the way they were
        # actually created. Two incidents can easily start inside the same second.
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        inc = Incident(self._root / f"{stamp}_{uuid.uuid4().hex[:6]}", mode=mode, on_close=self._mark_closed)
        self._active.add(inc.dir)
        return inc

    def _mark_closed(self, inc: "Incident") -> None:
        self._active.discard(inc.dir)

    @staticmethod
    def _dir_size(d: Path) -> int:
        return sum(f.stat().st_size for f in d.rglob("*") if f.is_file())

    def over_quota(self, d: Path) -> bool:
        """True if this one directory alone exceeds the quota. Used by the
        agent's mid-incident guard: enforce_quota() never touches the active
        incident, so the agent stops adding to it instead."""
        return self._dir_size(d) > self._quota

    def enforce_quota(self) -> None:
        # Sort by name, which carries the creation time down to the microsecond.
        # st_ctime looked finer but is only ~1ms on Windows: two incidents started in
        # the same millisecond got identical values, and sorted() being stable then
        # fell back to directory order — which is the random suffix. That deleted the
        # newest incident instead of the oldest roughly once every thirty runs.
        dirs = sorted((d for d in self._root.iterdir() if d.is_dir()), key=lambda d: d.name)
        sizes = {d: self._dir_size(d) for d in dirs}
        total = sum(sizes.values())
        for d in dirs:
            if total <= self._quota:
                break
            if d in self._active:
                continue
            total -= sizes[d]
            shutil.rmtree(d, ignore_errors=True)

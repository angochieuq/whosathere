import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Incident:
    def __init__(self, dir: Path, mode: str):
        self.dir = dir
        self.id = dir.name
        self.dir.mkdir(parents=True, exist_ok=True)
        self._seq = 0
        self.log("incident_start", mode=mode)

    def _next(self, prefix: str, ext: str) -> Path:
        self._seq += 1
        return self.dir / f"{prefix}_{self._seq:04d}{ext}"

    def add_webcam(self, frame_bgr: np.ndarray) -> Path:
        p = self._next("webcam", ".jpg")
        cv2.imwrite(str(p), frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 85])
        self.log("webcam_photo", file=p.name)
        return p

    def add_screenshot(self, png: bytes) -> Path:
        p = self._next("screen", ".png")
        p.write_bytes(png)
        self.log("screenshot", file=p.name)
        return p

    def log(self, event: str, **fields) -> None:
        line = {"ts": _now(), "event": event, **fields}
        with (self.dir / "timeline.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")

    def close(self) -> None:
        self.log("incident_end")


class IncidentRecorder:
    def __init__(self, root: Path, quota_mb: int):
        self._root = root
        self._quota = quota_mb * 1024 * 1024
        self._root.mkdir(parents=True, exist_ok=True)

    def start(self, mode: str) -> Incident:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return Incident(self._root / f"{stamp}_{uuid.uuid4().hex[:6]}", mode=mode)

    def enforce_quota(self) -> None:
        # st_ctime = creation time on Windows; dir-name timestamp only has 1s resolution
        dirs = sorted([d for d in self._root.iterdir() if d.is_dir()], key=lambda d: d.stat().st_ctime)
        while dirs and self._total_size() > self._quota:
            shutil.rmtree(dirs.pop(0), ignore_errors=True)

    def _total_size(self) -> int:
        return sum(f.stat().st_size for f in self._root.rglob("*") if f.is_file())

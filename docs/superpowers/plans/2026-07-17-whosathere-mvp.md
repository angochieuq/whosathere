# WhoSatHere MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Windows MVP of WhoSatHere — webcam watchdog that arms on screen lock, recognizes the enrolled owner, records evidence (webcam photos, screenshots, timeline) on stranger detection, and alerts via Telegram/webhook.

**Architecture:** Single Python user-session agent. OS triggers (session lock/unlock) drive a pure-Python policy state machine (DISARMED → ARMED → GRACE → INCIDENT). A capture loop feeds frames through motion gate → face detect/match (ONNX, local). Incidents are recorded to app-data with quota rotation and dispatched to pluggable notifiers.

**Tech Stack:** Python 3.11+, opencv-python, insightface + onnxruntime (buffalo_sc models), mss, pywin32, pystray, pydantic, httpx, keyring, pytest.

## Global Constraints

- Python >= 3.11; package name `whosathere`; src layout `src/whosathere/`.
- Windows-only OS hooks in MVP, but all OS-specific code lives behind `triggers/base.py` and `capture/` so macOS/Linux can be added without touching policy/vision.
- 100% local face recognition — no cloud calls except user-configured notifier channels.
- Face match: cosine similarity, default threshold `0.42`; suspect rule: `3` stranger frames within `10.0` s; grace period `60.0` s; frame interval `1.5` s; screenshot interval `5.0` s; incident quota `500` MB.
- Telegram token stored via `keyring` (Windows Credential Manager), service name `whosathere`, username `telegram_token` — never in config files.
- No audio capture. No video streaming — still photos only.
- License MIT. Conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- All tests must run headless on CI (`windows-latest`); anything needing a real webcam/model download is marked `@pytest.mark.hardware` and excluded by default.

---

### Task 1: Project scaffold + config module

**Files:**
- Create: `pyproject.toml`
- Create: `src/whosathere/__init__.py`
- Create: `src/whosathere/config.py`
- Create: `tests/test_config.py`
- Create: `.gitignore`

**Interfaces:**
- Produces: `Config` (pydantic model, fields listed in code below), `load_config(path: Path | None = None) -> Config`, `app_data_dir() -> Path`.

- [ ] **Step 1: Write scaffold**

`pyproject.toml`:

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "whosathere"
version = "0.1.0"
description = "A security camera for your computer - Camera an ninh cho may tinh cua ban"
requires-python = ">=3.11"
license = { text = "MIT" }
dependencies = [
    "pydantic>=2.7",
    "pyyaml>=6.0",
    "numpy>=1.26",
    "opencv-python>=4.9",
    "insightface>=0.7.3",
    "onnxruntime>=1.17",
    "mss>=9.0",
    "httpx>=0.27",
    "keyring>=25.0",
    "pystray>=0.19",
    "pillow>=10.0",
    "pywin32>=306; sys_platform == 'win32'",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-httpx>=0.30"]

[project.scripts]
whosathere = "whosathere.app.main:main"

[tool.pytest.ini_options]
markers = ["hardware: needs real webcam or downloaded models"]
addopts = "-m 'not hardware'"
```

`.gitignore`:

```
__pycache__/
*.egg-info/
dist/
build/
.venv/
```

`src/whosathere/__init__.py`:

```python
__version__ = "0.1.0"
```

- [ ] **Step 2: Write the failing test**

`tests/test_config.py`:

```python
from pathlib import Path

from whosathere.config import Config, load_config


def test_defaults():
    cfg = Config()
    assert cfg.frame_interval_s == 1.5
    assert cfg.suspect_frames == 3
    assert cfg.suspect_window_s == 10.0
    assert cfg.grace_period_s == 60.0
    assert cfg.match_threshold == 0.42
    assert cfg.screenshot_interval_s == 5.0
    assert cfg.incident_quota_mb == 500
    assert cfg.arm_on_lock is True
    assert cfg.telegram.enabled is False
    assert cfg.webhook_url == ""


def test_load_missing_file_returns_defaults(tmp_path: Path):
    cfg = load_config(tmp_path / "nope.yaml")
    assert cfg == Config()


def test_load_roundtrip(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text("frame_interval_s: 2.0\ntelegram:\n  enabled: true\n  chat_id: '123'\n")
    cfg = load_config(p)
    assert cfg.frame_interval_s == 2.0
    assert cfg.telegram.enabled is True
    assert cfg.telegram.chat_id == "123"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pip install -e .[dev]` then `pytest tests/test_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'whosathere.config'`

- [ ] **Step 4: Implement config**

`src/whosathere/config.py`:

```python
import os
from pathlib import Path

import yaml
from pydantic import BaseModel


class TelegramConfig(BaseModel):
    enabled: bool = False
    chat_id: str = ""


class Config(BaseModel):
    frame_interval_s: float = 1.5
    suspect_frames: int = 3
    suspect_window_s: float = 10.0
    grace_period_s: float = 60.0
    match_threshold: float = 0.42
    screenshot_interval_s: float = 5.0
    incident_quota_mb: int = 500
    arm_on_lock: bool = True
    telegram: TelegramConfig = TelegramConfig()
    webhook_url: str = ""


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "share"))
    d = Path(base) / "WhoSatHere"
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    return app_data_dir() / "config.yaml"


def load_config(path: Path | None = None) -> Config:
    p = path or config_path()
    if not p.exists():
        return Config()
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return Config.model_validate(data)


def save_config(cfg: Config, path: Path | None = None) -> None:
    p = path or config_path()
    p.write_text(yaml.safe_dump(cfg.model_dump(), sort_keys=False), encoding="utf-8")
```

- [ ] **Step 5: Run tests, expect PASS**

Run: `pytest tests/test_config.py -v`
Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml .gitignore src tests
git commit -m "feat: project scaffold and config module"
```

---

### Task 2: Policy engine state machine

**Files:**
- Create: `src/whosathere/policy/__init__.py`
- Create: `src/whosathere/policy/engine.py`
- Create: `tests/test_policy.py`

**Interfaces:**
- Consumes: `Config` from Task 1.
- Produces:
  - `State` enum: `DISARMED, ARMED, GRACE, INCIDENT`
  - `Observation` enum: `OWNER, STRANGER, NO_FACE`
  - `Action` enum: `START_INCIDENT_WEBCAM, START_INCIDENT_FULL, STOP_INCIDENT`
  - `PolicyEngine(config: Config, clock: Callable[[], float])` with methods `on_lock() -> list[Action]`, `on_unlock() -> list[Action]`, `on_manual_arm() -> list[Action]`, `on_manual_disarm() -> list[Action]`, `on_observation(obs: Observation) -> list[Action]`, `tick() -> list[Action]`, property `state: State`.

- [ ] **Step 1: Write the failing tests**

`tests/test_policy.py`:

```python
from whosathere.config import Config
from whosathere.policy.engine import Action, Observation, PolicyEngine, State


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make_engine():
    clock = FakeClock()
    return PolicyEngine(Config(), clock=clock), clock


def test_lock_arms():
    eng, _ = make_engine()
    eng.on_lock()
    assert eng.state is State.ARMED


def test_owner_keeps_armed_silent():
    eng, _ = make_engine()
    eng.on_lock()
    assert eng.on_observation(Observation.OWNER) == []
    assert eng.state is State.ARMED


def test_three_stranger_frames_within_window_fire_incident():
    eng, clock = make_engine()
    eng.on_lock()
    assert eng.on_observation(Observation.STRANGER) == []
    clock.t += 2
    assert eng.on_observation(Observation.STRANGER) == []
    clock.t += 2
    assert eng.on_observation(Observation.STRANGER) == [Action.START_INCIDENT_WEBCAM]
    assert eng.state is State.INCIDENT


def test_stranger_frames_outside_window_do_not_fire():
    eng, clock = make_engine()
    eng.on_lock()
    eng.on_observation(Observation.STRANGER)
    clock.t += 6
    eng.on_observation(Observation.STRANGER)
    clock.t += 6  # first frame now 12s old, outside 10s window
    assert eng.on_observation(Observation.STRANGER) == []
    assert eng.state is State.ARMED


def test_unlock_enters_grace_then_owner_disarms():
    eng, clock = make_engine()
    eng.on_lock()
    eng.on_unlock()
    assert eng.state is State.GRACE
    clock.t += 5
    assert eng.on_observation(Observation.OWNER) == []
    assert eng.state is State.DISARMED


def test_grace_timeout_without_owner_fires_full_incident():
    eng, clock = make_engine()
    eng.on_lock()
    eng.on_unlock()
    clock.t += 61
    assert eng.tick() == [Action.START_INCIDENT_FULL]
    assert eng.state is State.INCIDENT


def test_stranger_in_grace_fires_full_incident_immediately():
    eng, _ = make_engine()
    eng.on_lock()
    eng.on_unlock()
    assert eng.on_observation(Observation.STRANGER) == [Action.START_INCIDENT_FULL]


def test_manual_disarm_stops_incident():
    eng, _ = make_engine()
    eng.on_manual_arm()
    eng.on_observation(Observation.STRANGER)
    eng.on_observation(Observation.STRANGER)
    eng.on_observation(Observation.STRANGER)
    assert eng.state is State.INCIDENT
    assert eng.on_manual_disarm() == [Action.STOP_INCIDENT]
    assert eng.state is State.DISARMED


def test_unlock_while_disarmed_is_noop():
    eng, _ = make_engine()
    assert eng.on_unlock() == []
    assert eng.state is State.DISARMED
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_policy.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'whosathere.policy'`

- [ ] **Step 3: Implement**

`src/whosathere/policy/__init__.py`: empty file.

`src/whosathere/policy/engine.py`:

```python
import time
from collections import deque
from enum import Enum, auto
from typing import Callable

from whosathere.config import Config


class State(Enum):
    DISARMED = auto()
    ARMED = auto()
    GRACE = auto()
    INCIDENT = auto()


class Observation(Enum):
    OWNER = auto()
    STRANGER = auto()
    NO_FACE = auto()


class Action(Enum):
    START_INCIDENT_WEBCAM = auto()
    START_INCIDENT_FULL = auto()
    STOP_INCIDENT = auto()


class PolicyEngine:
    def __init__(self, config: Config, clock: Callable[[], float] = time.monotonic):
        self._cfg = config
        self._clock = clock
        self._state = State.DISARMED
        self._stranger_times: deque[float] = deque()
        self._grace_started = 0.0

    @property
    def state(self) -> State:
        return self._state

    def on_lock(self) -> list[Action]:
        if self._cfg.arm_on_lock and self._state is State.DISARMED:
            self._enter(State.ARMED)
        return []

    def on_unlock(self) -> list[Action]:
        if self._state is State.ARMED:
            self._enter(State.GRACE)
            self._grace_started = self._clock()
        return []

    def on_manual_arm(self) -> list[Action]:
        if self._state is State.DISARMED:
            self._enter(State.ARMED)
        return []

    def on_manual_disarm(self) -> list[Action]:
        was_incident = self._state is State.INCIDENT
        self._enter(State.DISARMED)
        return [Action.STOP_INCIDENT] if was_incident else []

    def on_observation(self, obs: Observation) -> list[Action]:
        now = self._clock()
        if self._state is State.ARMED:
            if obs is Observation.STRANGER:
                self._stranger_times.append(now)
                self._trim(now)
                if len(self._stranger_times) >= self._cfg.suspect_frames:
                    self._enter(State.INCIDENT)
                    return [Action.START_INCIDENT_WEBCAM]
            elif obs is Observation.OWNER:
                self._stranger_times.clear()
        elif self._state is State.GRACE:
            if obs is Observation.OWNER:
                self._enter(State.DISARMED)
            elif obs is Observation.STRANGER:
                self._enter(State.INCIDENT)
                return [Action.START_INCIDENT_FULL]
        return []

    def tick(self) -> list[Action]:
        if self._state is State.GRACE:
            if self._clock() - self._grace_started >= self._cfg.grace_period_s:
                self._enter(State.INCIDENT)
                return [Action.START_INCIDENT_FULL]
        return []

    def _trim(self, now: float) -> None:
        while self._stranger_times and now - self._stranger_times[0] > self._cfg.suspect_window_s:
            self._stranger_times.popleft()

    def _enter(self, state: State) -> None:
        self._state = state
        self._stranger_times.clear()
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_policy.py -v`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add src/whosathere/policy tests/test_policy.py
git commit -m "feat: policy engine state machine"
```

---

### Task 3: Motion gate

**Files:**
- Create: `src/whosathere/vision/__init__.py`
- Create: `src/whosathere/vision/gate.py`
- Create: `tests/test_gate.py`

**Interfaces:**
- Produces: `MotionGate(threshold: float = 6.0)` with `changed(frame_bgr: np.ndarray) -> bool` — returns True when mean abs diff vs previous frame exceeds threshold (first frame always True).

- [ ] **Step 1: Write the failing tests**

`tests/test_gate.py`:

```python
import numpy as np

from whosathere.vision.gate import MotionGate


def black(v=0):
    return np.full((120, 160, 3), v, dtype=np.uint8)


def test_first_frame_counts_as_motion():
    assert MotionGate().changed(black()) is True


def test_identical_frames_no_motion():
    g = MotionGate()
    g.changed(black())
    assert g.changed(black()) is False


def test_big_change_is_motion():
    g = MotionGate()
    g.changed(black(0))
    assert g.changed(black(200)) is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_gate.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`src/whosathere/vision/__init__.py`: empty file.

`src/whosathere/vision/gate.py`:

```python
import cv2
import numpy as np


class MotionGate:
    """Cheap frame-diff gate so face detection only runs when something moved."""

    def __init__(self, threshold: float = 6.0):
        self._threshold = threshold
        self._prev: np.ndarray | None = None

    def changed(self, frame_bgr: np.ndarray) -> bool:
        small = cv2.cvtColor(cv2.resize(frame_bgr, (80, 60)), cv2.COLOR_BGR2GRAY)
        if self._prev is None:
            self._prev = small
            return True
        diff = float(np.mean(cv2.absdiff(small, self._prev)))
        self._prev = small
        return diff > self._threshold
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_gate.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/whosathere/vision tests/test_gate.py
git commit -m "feat: motion gate"
```

---

### Task 4: Face matcher + face pipeline

**Files:**
- Create: `src/whosathere/vision/face.py`
- Create: `tests/test_face.py`

**Interfaces:**
- Consumes: `Config.match_threshold`.
- Produces:
  - `FaceMatcher(owner_embeddings: np.ndarray, threshold: float)` with `match(embedding: np.ndarray) -> tuple[bool, float]` (embeddings are L2-normalized 512-d vectors; score = max cosine similarity).
  - `FacePipeline()` with `embeddings(frame_bgr: np.ndarray) -> list[np.ndarray]` — wraps insightface `FaceAnalysis(name="buffalo_sc")`, returns `normed_embedding` per detected face. Model download happens inside insightface on first use.

- [ ] **Step 1: Write the failing tests (matcher only — pure numpy, CI-safe)**

`tests/test_face.py`:

```python
import numpy as np
import pytest

from whosathere.vision.face import FaceMatcher


def unit(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=512).astype(np.float32)
    return v / np.linalg.norm(v)


def test_same_embedding_matches():
    e = unit(1)
    ok, score = FaceMatcher(np.stack([e]), threshold=0.42).match(e)
    assert ok is True
    assert score == pytest.approx(1.0, abs=1e-5)


def test_random_other_embedding_rejected():
    m = FaceMatcher(np.stack([unit(1)]), threshold=0.42)
    ok, score = m.match(unit(2))
    assert ok is False
    assert score < 0.42


def test_best_of_multiple_owner_embeddings_wins():
    e1, e2 = unit(1), unit(2)
    m = FaceMatcher(np.stack([e1, e2]), threshold=0.42)
    ok, score = m.match(e2)
    assert ok is True


@pytest.mark.hardware
def test_pipeline_finds_no_face_on_black_frame():
    from whosathere.vision.face import FacePipeline

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    assert FacePipeline().embeddings(frame) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_face.py -v`
Expected: FAIL with `ImportError: cannot import name 'FaceMatcher'`

- [ ] **Step 3: Implement**

`src/whosathere/vision/face.py`:

```python
import numpy as np


class FaceMatcher:
    def __init__(self, owner_embeddings: np.ndarray, threshold: float):
        if owner_embeddings.ndim != 2:
            raise ValueError("owner_embeddings must be (n, 512)")
        norms = np.linalg.norm(owner_embeddings, axis=1, keepdims=True)
        self._owners = owner_embeddings / norms
        self._threshold = threshold

    def match(self, embedding: np.ndarray) -> tuple[bool, float]:
        e = embedding / np.linalg.norm(embedding)
        score = float(np.max(self._owners @ e))
        return score >= self._threshold, score


class FacePipeline:
    """Detect faces and produce 512-d normalized embeddings. Heavy import kept lazy."""

    def __init__(self):
        from insightface.app import FaceAnalysis

        self._app = FaceAnalysis(name="buffalo_sc", providers=["CPUExecutionProvider"])
        self._app.prepare(ctx_id=0, det_size=(640, 640))

    def embeddings(self, frame_bgr: np.ndarray) -> list[np.ndarray]:
        return [f.normed_embedding for f in self._app.get(frame_bgr)]
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_face.py -v`
Expected: 3 passed, 1 deselected (hardware)

- [ ] **Step 5: Commit**

```bash
git add src/whosathere/vision/face.py tests/test_face.py
git commit -m "feat: face matcher and insightface pipeline"
```

---

### Task 5: Owner store + enrollment logic

**Files:**
- Create: `src/whosathere/enroll/__init__.py`
- Create: `src/whosathere/enroll/store.py`
- Create: `src/whosathere/enroll/wizard.py`
- Create: `tests/test_enroll.py`

**Interfaces:**
- Consumes: `FacePipeline.embeddings`, `app_data_dir`.
- Produces:
  - `OwnerStore(path: Path)` with `save(name: str, embeddings: list[np.ndarray]) -> None`, `load_all() -> np.ndarray` (stacked (n,512), raises `NoOwnersError` when empty), `names() -> list[str]`.
  - `run_enrollment(name: str, camera, pipeline, store, shots: int = 8) -> int` — pulls frames from `camera.read()` (returns `np.ndarray | None`), keeps frames with exactly one face, saves embeddings, returns count saved.

- [ ] **Step 1: Write the failing tests**

`tests/test_enroll.py`:

```python
import numpy as np
import pytest

from whosathere.enroll.store import NoOwnersError, OwnerStore
from whosathere.enroll.wizard import run_enrollment


def unit(seed):
    rng = np.random.default_rng(seed)
    v = rng.normal(size=512).astype(np.float32)
    return v / np.linalg.norm(v)


def test_store_roundtrip(tmp_path):
    s = OwnerStore(tmp_path / "owners.npz")
    s.save("anh", [unit(1), unit(2)])
    s.save("vo", [unit(3)])
    assert s.load_all().shape == (3, 512)
    assert set(s.names()) == {"anh", "vo"}


def test_empty_store_raises(tmp_path):
    with pytest.raises(NoOwnersError):
        OwnerStore(tmp_path / "owners.npz").load_all()


class FakeCamera:
    def __init__(self, frames):
        self._frames = list(frames)

    def read(self):
        return self._frames.pop(0) if self._frames else None


class FakePipeline:
    def __init__(self, per_frame):
        self._per_frame = list(per_frame)

    def embeddings(self, frame):
        return self._per_frame.pop(0)


def test_enrollment_keeps_only_single_face_frames(tmp_path):
    frames = [np.zeros((4, 4, 3), np.uint8)] * 5
    per_frame = [[unit(1)], [], [unit(2), unit(3)], [unit(4)], [unit(5)]]
    store = OwnerStore(tmp_path / "owners.npz")
    n = run_enrollment("anh", FakeCamera(frames), FakePipeline(per_frame), store, shots=3)
    assert n == 3  # frames with 0 or 2 faces skipped
    assert store.load_all().shape == (3, 512)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_enroll.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`src/whosathere/enroll/__init__.py`: empty file.

`src/whosathere/enroll/store.py`:

```python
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
```

`src/whosathere/enroll/wizard.py`:

```python
import time


def run_enrollment(name: str, camera, pipeline, store, shots: int = 8) -> int:
    """Capture frames until `shots` single-face frames collected; save embeddings."""
    collected = []
    while len(collected) < shots:
        frame = camera.read()
        if frame is None:
            break
        embs = pipeline.embeddings(frame)
        if len(embs) == 1:
            collected.append(embs[0])
            print(f"[whosathere] captured {len(collected)}/{shots}")
        time.sleep(0)  # yield; real camera paces itself
    if collected:
        store.save(name, collected)
    return len(collected)
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_enroll.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/whosathere/enroll tests/test_enroll.py
git commit -m "feat: owner store and enrollment"
```

---

### Task 6: Camera + screenshot capture

**Files:**
- Create: `src/whosathere/capture/__init__.py`
- Create: `src/whosathere/capture/camera.py`
- Create: `src/whosathere/capture/screen.py`
- Create: `tests/test_capture.py`

**Interfaces:**
- Produces:
  - `Camera(index: int = 0)` with `read() -> np.ndarray | None` (BGR frame or None on failure; reopens with backoff internally), `close() -> None`.
  - `grab_screenshot() -> bytes` — PNG bytes of primary monitor (raises `ScreenshotError` on failure).
  - `active_window_title() -> str` — foreground window title, `""` off-Windows or on failure.

- [ ] **Step 1: Write the failing tests**

`tests/test_capture.py`:

```python
import sys

import pytest

from whosathere.capture.screen import active_window_title, grab_screenshot


def test_active_window_title_returns_str():
    assert isinstance(active_window_title(), str)


@pytest.mark.skipif(sys.platform != "win32", reason="needs a display")
def test_screenshot_is_png():
    data = grab_screenshot()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.hardware
def test_camera_reads_frame():
    from whosathere.capture.camera import Camera

    cam = Camera()
    frame = cam.read()
    cam.close()
    assert frame is not None and frame.ndim == 3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_capture.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`src/whosathere/capture/__init__.py`: empty file.

`src/whosathere/capture/camera.py`:

```python
import sys
import time

import cv2
import numpy as np


class Camera:
    def __init__(self, index: int = 0):
        self._index = index
        self._cap: cv2.VideoCapture | None = None
        self._next_retry = 0.0
        self._backoff = 1.0

    def _open(self) -> None:
        backend = cv2.CAP_MSMF if sys.platform == "win32" else cv2.CAP_ANY
        self._cap = cv2.VideoCapture(self._index, backend)

    def read(self) -> np.ndarray | None:
        now = time.monotonic()
        if self._cap is None or not self._cap.isOpened():
            if now < self._next_retry:
                return None
            self._open()
        assert self._cap is not None
        ok, frame = self._cap.read()
        if not ok:
            self._cap.release()
            self._cap = None
            self._next_retry = now + self._backoff
            self._backoff = min(self._backoff * 2, 30.0)
            return None
        self._backoff = 1.0
        return frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
```

`src/whosathere/capture/screen.py`:

```python
import io
import sys


class ScreenshotError(Exception):
    pass


def grab_screenshot() -> bytes:
    try:
        import mss
        from PIL import Image

        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[1])
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()
    except Exception as e:  # locked secure desktop, no display, etc.
        raise ScreenshotError(str(e)) from e


def active_window_title() -> str:
    if sys.platform != "win32":
        return ""
    try:
        import win32gui

        return win32gui.GetWindowText(win32gui.GetForegroundWindow())
    except Exception:
        return ""
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_capture.py -v`
Expected: 2 passed, 1 deselected

- [ ] **Step 5: Commit**

```bash
git add src/whosathere/capture tests/test_capture.py
git commit -m "feat: camera and screenshot capture"
```

---

### Task 7: Incident recorder with quota rotation

**Files:**
- Create: `src/whosathere/incident/__init__.py`
- Create: `src/whosathere/incident/recorder.py`
- Create: `tests/test_recorder.py`

**Interfaces:**
- Consumes: `app_data_dir` (tests inject `root` explicitly).
- Produces:
  - `IncidentRecorder(root: Path, quota_mb: int)` with `start(mode: str) -> Incident` and `enforce_quota() -> None` (deletes oldest incident dirs until total size <= quota).
  - `Incident` with `id: str`, `dir: Path`, `add_webcam(frame_bgr) -> Path`, `add_screenshot(png: bytes) -> Path`, `log(event: str, **fields) -> None` (appends JSONL to `timeline.jsonl` with ISO timestamp), `close() -> None`.

- [ ] **Step 1: Write the failing tests**

`tests/test_recorder.py`:

```python
import json

import numpy as np

from whosathere.incident.recorder import IncidentRecorder


def frame():
    return np.zeros((48, 64, 3), dtype=np.uint8)


def test_incident_records_evidence(tmp_path):
    rec = IncidentRecorder(tmp_path, quota_mb=500)
    inc = rec.start(mode="webcam")
    p1 = inc.add_webcam(frame())
    p2 = inc.add_screenshot(b"\x89PNG\r\n\x1a\nfake")
    inc.log("stranger_detected", score=0.12)
    inc.close()
    assert p1.exists() and p1.suffix == ".jpg"
    assert p2.exists() and p2.suffix == ".png"
    lines = [json.loads(l) for l in (inc.dir / "timeline.jsonl").read_text().splitlines()]
    events = [l["event"] for l in lines]
    assert events[0] == "incident_start" and "stranger_detected" in events and events[-1] == "incident_end"
    assert all("ts" in l for l in lines)


def test_quota_deletes_oldest(tmp_path):
    rec = IncidentRecorder(tmp_path, quota_mb=0)  # quota 0 -> everything over
    a = rec.start(mode="webcam")
    a.add_screenshot(b"x" * 10_000)
    a.close()
    b = rec.start(mode="webcam")
    b.add_screenshot(b"x" * 10_000)
    b.close()
    rec.enforce_quota()
    assert not a.dir.exists()  # oldest gone
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_recorder.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`src/whosathere/incident/__init__.py`: empty file.

`src/whosathere/incident/recorder.py`:

```python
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
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_recorder.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add src/whosathere/incident tests/test_recorder.py
git commit -m "feat: incident recorder with quota rotation"
```

---

### Task 8: Notifiers (Telegram + webhook) with retry

**Files:**
- Create: `src/whosathere/notify/__init__.py`
- Create: `src/whosathere/notify/base.py`
- Create: `src/whosathere/notify/telegram.py`
- Create: `src/whosathere/notify/webhook.py`
- Create: `tests/test_notify.py`

**Interfaces:**
- Consumes: `Config.telegram`, `Config.webhook_url`; `keyring` for token.
- Produces:
  - `Alert` dataclass: `title: str`, `body: str`, `photo_jpeg: bytes | None`.
  - `Notifier` protocol: `name: str`, `send(alert: Alert) -> None` (raises on failure).
  - `Dispatcher(notifiers: list[Notifier], retries: int = 3, delay_s: float = 2.0)` with `dispatch(alert: Alert) -> dict[str, bool]` (per-notifier success; retries with fixed delay; never raises).
  - `TelegramNotifier(chat_id: str, token: str)`; `get_telegram_token() -> str | None` / `set_telegram_token(token: str)` via keyring service `whosathere`, user `telegram_token`.
  - `WebhookNotifier(url: str)` — POST JSON `{"title", "body", "has_photo"}`.

- [ ] **Step 1: Write the failing tests**

`tests/test_notify.py`:

```python
import httpx
import pytest

from whosathere.notify.base import Alert, Dispatcher
from whosathere.notify.telegram import TelegramNotifier
from whosathere.notify.webhook import WebhookNotifier


class FlakyNotifier:
    name = "flaky"

    def __init__(self, fail_times: int):
        self._fails = fail_times
        self.calls = 0

    def send(self, alert: Alert) -> None:
        self.calls += 1
        if self.calls <= self._fails:
            raise RuntimeError("boom")


def test_dispatcher_retries_then_succeeds():
    n = FlakyNotifier(fail_times=2)
    out = Dispatcher([n], retries=3, delay_s=0).dispatch(Alert("t", "b", None))
    assert out == {"flaky": True} and n.calls == 3


def test_dispatcher_gives_up_and_reports_false():
    n = FlakyNotifier(fail_times=99)
    out = Dispatcher([n], retries=2, delay_s=0).dispatch(Alert("t", "b", None))
    assert out == {"flaky": False}


def test_telegram_sends_photo(httpx_mock):
    httpx_mock.add_response(
        url="https://api.telegram.org/botTOK/sendPhoto", json={"ok": True}
    )
    TelegramNotifier(chat_id="42", token="TOK").send(Alert("Alert", "stranger", b"jpegbytes"))
    req = httpx_mock.get_request()
    assert b"jpegbytes" in req.read()


def test_telegram_text_only(httpx_mock):
    httpx_mock.add_response(
        url="https://api.telegram.org/botTOK/sendMessage", json={"ok": True}
    )
    TelegramNotifier(chat_id="42", token="TOK").send(Alert("Alert", "camera lost", None))


def test_webhook_posts_json(httpx_mock):
    httpx_mock.add_response(url="https://example.com/hook", json={})
    WebhookNotifier("https://example.com/hook").send(Alert("Alert", "x", b"p"))
    import json

    body = json.loads(httpx_mock.get_request().read())
    assert body == {"title": "Alert", "body": "x", "has_photo": True}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_notify.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`src/whosathere/notify/__init__.py`: empty file.

`src/whosathere/notify/base.py`:

```python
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
```

`src/whosathere/notify/telegram.py`:

```python
import httpx
import keyring

SERVICE = "whosathere"
TOKEN_USER = "telegram_token"


def get_telegram_token() -> str | None:
    return keyring.get_password(SERVICE, TOKEN_USER)


def set_telegram_token(token: str) -> None:
    keyring.set_password(SERVICE, TOKEN_USER, token)


class TelegramNotifier:
    name = "telegram"

    def __init__(self, chat_id: str, token: str):
        self._chat_id = chat_id
        self._base = f"https://api.telegram.org/bot{token}"

    def send(self, alert) -> None:
        text = f"{alert.title}\n{alert.body}"
        if alert.photo_jpeg:
            r = httpx.post(
                f"{self._base}/sendPhoto",
                data={"chat_id": self._chat_id, "caption": text},
                files={"photo": ("photo.jpg", alert.photo_jpeg, "image/jpeg")},
                timeout=20,
            )
        else:
            r = httpx.post(
                f"{self._base}/sendMessage",
                data={"chat_id": self._chat_id, "text": text},
                timeout=20,
            )
        r.raise_for_status()
```

`src/whosathere/notify/webhook.py`:

```python
import httpx


class WebhookNotifier:
    name = "webhook"

    def __init__(self, url: str):
        self._url = url

    def send(self, alert) -> None:
        httpx.post(
            self._url,
            json={"title": alert.title, "body": alert.body, "has_photo": alert.photo_jpeg is not None},
            timeout=20,
        ).raise_for_status()
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_notify.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add src/whosathere/notify tests/test_notify.py
git commit -m "feat: telegram and webhook notifiers with retry dispatcher"
```

---

### Task 9: Windows session triggers

**Files:**
- Create: `src/whosathere/triggers/__init__.py`
- Create: `src/whosathere/triggers/base.py`
- Create: `src/whosathere/triggers/windows.py`
- Create: `tests/test_triggers.py`

**Interfaces:**
- Produces:
  - `SessionTrigger` protocol: `start(on_lock: Callable[[], None], on_unlock: Callable[[], None]) -> None`, `stop() -> None`.
  - `WindowsSessionTrigger` — hidden window + `WTSRegisterSessionNotification`; dispatches `WTS_SESSION_LOCK` (0x7) → `on_lock`, `WTS_SESSION_UNLOCK` (0x8) → `on_unlock`. Message pump runs in a daemon thread.
  - Pure helper `decode_wts_event(wparam: int) -> str | None` returning `"lock"`, `"unlock"`, or `None` — unit-testable without Windows message loop.

- [ ] **Step 1: Write the failing test**

`tests/test_triggers.py`:

```python
from whosathere.triggers.windows import WTS_SESSION_LOCK, WTS_SESSION_UNLOCK, decode_wts_event


def test_decode_lock():
    assert decode_wts_event(WTS_SESSION_LOCK) == "lock"


def test_decode_unlock():
    assert decode_wts_event(WTS_SESSION_UNLOCK) == "unlock"


def test_decode_other_is_none():
    assert decode_wts_event(0x1) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_triggers.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`src/whosathere/triggers/__init__.py`: empty file.

`src/whosathere/triggers/base.py`:

```python
from typing import Callable, Protocol


class SessionTrigger(Protocol):
    def start(self, on_lock: Callable[[], None], on_unlock: Callable[[], None]) -> None: ...

    def stop(self) -> None: ...
```

`src/whosathere/triggers/windows.py`:

```python
import threading

WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
WM_WTSSESSION_CHANGE = 0x02B1
NOTIFY_FOR_THIS_SESSION = 0


def decode_wts_event(wparam: int) -> str | None:
    if wparam == WTS_SESSION_LOCK:
        return "lock"
    if wparam == WTS_SESSION_UNLOCK:
        return "unlock"
    return None


class WindowsSessionTrigger:
    """Hidden message-only window that receives WTS session change events."""

    def __init__(self):
        self._thread: threading.Thread | None = None
        self._hwnd = None

    def start(self, on_lock, on_unlock) -> None:
        def pump():
            import win32api
            import win32con
            import win32gui
            import win32ts

            def wndproc(hwnd, msg, wparam, lparam):
                if msg == WM_WTSSESSION_CHANGE:
                    kind = decode_wts_event(wparam)
                    if kind == "lock":
                        on_lock()
                    elif kind == "unlock":
                        on_unlock()
                return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

            wc = win32gui.WNDCLASS()
            wc.lpszClassName = "WhoSatHereTrigger"
            wc.hInstance = win32api.GetModuleHandle(None)
            wc.lpfnWndProc = wndproc
            atom = win32gui.RegisterClass(wc)
            self._hwnd = win32gui.CreateWindow(
                atom, "whosathere", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None
            )
            win32ts.WTSRegisterSessionNotification(self._hwnd, NOTIFY_FOR_THIS_SESSION)
            win32gui.PumpMessages()

        self._thread = threading.Thread(target=pump, daemon=True, name="wts-trigger")
        self._thread.start()

    def stop(self) -> None:
        if self._hwnd:
            import win32gui

            win32gui.PostMessage(self._hwnd, 0x0012, 0, 0)  # WM_QUIT via PostQuitMessage path
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_triggers.py -v`
Expected: 3 passed

- [ ] **Step 5: Manual verify on Windows**

Run: `python -c "from whosathere.triggers.windows import WindowsSessionTrigger; import time; t=WindowsSessionTrigger(); t.start(lambda: print('LOCK'), lambda: print('UNLOCK')); time.sleep(60)"` then press Win+L, unlock.
Expected: console prints `LOCK` then `UNLOCK`.

- [ ] **Step 6: Commit**

```bash
git add src/whosathere/triggers tests/test_triggers.py
git commit -m "feat: windows session lock/unlock trigger"
```

---

### Task 10: Watcher orchestration (agent core)

**Files:**
- Create: `src/whosathere/app/__init__.py`
- Create: `src/whosathere/app/agent.py`
- Create: `tests/test_agent.py`

**Interfaces:**
- Consumes: everything above — exact names: `PolicyEngine`, `State`, `Observation`, `Action`, `MotionGate`, `FaceMatcher`, `Camera.read`, `grab_screenshot`, `active_window_title`, `IncidentRecorder`, `Dispatcher`, `Alert`.
- Produces: `Agent(config, camera, pipeline, matcher, gate, policy, recorder, dispatcher, screenshot_fn=grab_screenshot, window_fn=active_window_title, clock=time.monotonic)` (all keyword arguments) with:
  - `step() -> None` — one iteration: read frame → (if state active) motion gate → faces → best observation → policy → execute actions; while in INCIDENT also `record_evidence(frame)`.
  - `on_lock()/on_unlock()/arm()/disarm()` — forward to policy, execute returned actions.
  - Observation rule: any matched face → `OWNER`; faces but none matched → `STRANGER`; no faces → `NO_FACE`.
  - Incident evidence: webcam photo every step; in `full` mode also screenshot + active window title every `screenshot_interval_s`.
  - First webcam photo of an incident goes out as `Alert(title="WhoSatHere: stranger detected", ...)` with JPEG bytes.

- [ ] **Step 1: Write the failing tests**

`tests/test_agent.py`:

```python
import numpy as np

from whosathere.app.agent import Agent
from whosathere.config import Config
from whosathere.incident.recorder import IncidentRecorder
from whosathere.notify.base import Alert, Dispatcher
from whosathere.policy.engine import PolicyEngine, State


def unit(seed):
    rng = np.random.default_rng(seed)
    v = rng.normal(size=512).astype(np.float32)
    return v / np.linalg.norm(v)


OWNER = unit(1)
STRANGER = unit(2)


class FakeCamera:
    def __init__(self):
        self.frame = np.zeros((48, 64, 3), np.uint8)

    def read(self):
        return self.frame


class FakePipeline:
    def __init__(self):
        self.result = []

    def embeddings(self, frame):
        return self.result


class FakeMatcher:
    def match(self, e):
        score = float(OWNER @ e)
        return score > 0.9, score


class AlwaysMotion:
    def changed(self, frame):
        return True


class SpyNotifier:
    name = "spy"

    def __init__(self):
        self.alerts = []

    def send(self, alert: Alert):
        self.alerts.append(alert)


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def make_agent(tmp_path):
    cfg = Config()
    clock = FakeClock()
    pipeline = FakePipeline()
    spy = SpyNotifier()
    agent = Agent(
        config=cfg,
        camera=FakeCamera(),
        pipeline=pipeline,
        matcher=FakeMatcher(),
        gate=AlwaysMotion(),
        policy=PolicyEngine(cfg, clock=clock),
        recorder=IncidentRecorder(tmp_path, quota_mb=500),
        dispatcher=Dispatcher([spy], retries=1, delay_s=0),
        screenshot_fn=lambda: b"\x89PNGfake",
        window_fn=lambda: "notepad.exe",
        clock=clock,
    )
    return agent, pipeline, spy, clock


def test_owner_at_locked_machine_stays_silent(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    pipeline.result = [OWNER]
    for _ in range(5):
        agent.step()
        clock.t += 2
    assert spy.alerts == []
    assert agent.policy.state is State.ARMED


def test_stranger_fires_incident_and_alert(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    assert agent.policy.state is State.INCIDENT
    assert len(spy.alerts) == 1
    assert spy.alerts[0].photo_jpeg is not None
    assert agent.current_incident is not None


def test_full_mode_records_screenshots(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    agent.on_unlock()  # GRACE
    pipeline.result = [STRANGER]
    agent.step()  # stranger in grace -> full incident
    clock.t += 6
    agent.step()
    files = list(agent.current_incident.dir.iterdir())
    assert any(f.suffix == ".png" for f in files)  # screenshot saved
    assert any(f.suffix == ".jpg" for f in files)  # webcam saved


def test_disarm_closes_incident(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.arm()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    agent.disarm()
    assert agent.current_incident is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_agent.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`src/whosathere/app/__init__.py`: empty file.

`src/whosathere/app/agent.py`:

```python
import time
from typing import Callable

import cv2
import numpy as np

from whosathere.capture.screen import ScreenshotError, active_window_title, grab_screenshot
from whosathere.config import Config
from whosathere.incident.recorder import Incident, IncidentRecorder
from whosathere.notify.base import Alert, Dispatcher
from whosathere.policy.engine import Action, Observation, PolicyEngine, State


class Agent:
    def __init__(
        self,
        config: Config,
        camera,
        pipeline,
        matcher,
        gate,
        policy: PolicyEngine,
        recorder: IncidentRecorder,
        dispatcher: Dispatcher,
        screenshot_fn: Callable[[], bytes] = grab_screenshot,
        window_fn: Callable[[], str] = active_window_title,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._cfg = config
        self._camera = camera
        self._pipeline = pipeline
        self._matcher = matcher
        self._gate = gate
        self.policy = policy
        self._recorder = recorder
        self._dispatcher = dispatcher
        self._screenshot = screenshot_fn
        self._window = window_fn
        self._clock = clock
        self.current_incident: Incident | None = None
        self._incident_mode = "webcam"
        self._last_screenshot = 0.0
        self._alert_sent = False

    # -- external events ----------------------------------------------------
    def on_lock(self) -> None:
        self._execute(self.policy.on_lock())

    def on_unlock(self) -> None:
        self._execute(self.policy.on_unlock())

    def arm(self) -> None:
        self._execute(self.policy.on_manual_arm())

    def disarm(self) -> None:
        self._execute(self.policy.on_manual_disarm())

    # -- main loop iteration -------------------------------------------------
    def step(self) -> None:
        self._execute(self.policy.tick())
        if self.policy.state is State.DISARMED:
            return
        frame = self._camera.read()
        if frame is None:
            self._camera_lost()
            return
        if self._gate.changed(frame):
            obs = self._observe(frame)
            self._execute(self.policy.on_observation(obs), frame=frame)
        if self.policy.state is State.INCIDENT and self.current_incident:
            self._record(frame)

    def _observe(self, frame: np.ndarray) -> Observation:
        embs = self._pipeline.embeddings(frame)
        if not embs:
            return Observation.NO_FACE
        results = [self._matcher.match(e) for e in embs]
        if any(ok for ok, _ in results):
            return Observation.OWNER
        return Observation.STRANGER

    def _execute(self, actions: list[Action], frame: np.ndarray | None = None) -> None:
        for a in actions:
            if a in (Action.START_INCIDENT_WEBCAM, Action.START_INCIDENT_FULL):
                self._incident_mode = "full" if a is Action.START_INCIDENT_FULL else "webcam"
                self.current_incident = self._recorder.start(mode=self._incident_mode)
                self._alert_sent = False
                if frame is not None:
                    self._record(frame)
            elif a is Action.STOP_INCIDENT and self.current_incident:
                self.current_incident.close()
                self.current_incident = None
                self._recorder.enforce_quota()

    def _record(self, frame: np.ndarray) -> None:
        inc = self.current_incident
        assert inc is not None
        inc.add_webcam(frame)
        if not self._alert_sent:
            self._alert_sent = True
            ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
            alert = Alert(
                title="WhoSatHere: stranger detected",
                body=f"mode={self._incident_mode} incident={inc.id}",
                photo_jpeg=jpeg.tobytes() if ok else None,
            )
            inc.log("alert_dispatch", results=self._dispatcher.dispatch(alert))
        if self._incident_mode == "full":
            now = self._clock()
            if now - self._last_screenshot >= self._cfg.screenshot_interval_s:
                self._last_screenshot = now
                try:
                    inc.add_screenshot(self._screenshot())
                    inc.log("active_window", title=self._window())
                except ScreenshotError as e:
                    inc.log("screenshot_failed", error=str(e))

    def _camera_lost(self) -> None:
        if self.policy.state in (State.ARMED, State.INCIDENT) and self.current_incident:
            self.current_incident.log("camera_lost")
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_agent.py -v`
Expected: 4 passed

Note: `test_full_mode_records_screenshots` — the first `step()` fires the full incident and saves a webcam jpg; at clock 0 the screenshot interval check (`0 - 0 >= 5`) is False, so the png is saved by the second `step()` after `clock.t += 6`.

- [ ] **Step 5: Run whole suite, expect PASS**

Run: `pytest -v`
Expected: all pass, hardware deselected

- [ ] **Step 6: Commit**

```bash
git add src/whosathere/app tests/test_agent.py
git commit -m "feat: agent orchestration wiring policy, vision, evidence, alerts"
```

---

### Task 11: CLI entrypoint + tray app + autostart

**Files:**
- Create: `src/whosathere/app/main.py`
- Create: `src/whosathere/app/tray.py`
- Create: `src/whosathere/app/autostart.py`
- Test: manual (UI/registry); unit test for autostart command string in `tests/test_autostart.py`

**Interfaces:**
- Consumes: `Agent`, `WindowsSessionTrigger`, `run_enrollment`, `OwnerStore`, notifier constructors, `load_config`.
- Produces:
  - CLI: `whosathere run` (tray + agent loop), `whosathere enroll --name NAME`, `whosathere set-telegram-token TOKEN`, `whosathere calibrate` (prints live match score so user tunes threshold).
  - `autostart_command() -> str`, `enable_autostart()`, `disable_autostart()` (registry `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, value name `WhoSatHere`).

- [ ] **Step 1: Write the failing test**

`tests/test_autostart.py`:

```python
import sys

from whosathere.app.autostart import autostart_command


def test_autostart_command_points_at_current_interpreter():
    cmd = autostart_command()
    assert sys.executable in cmd
    assert cmd.endswith("run")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_autostart.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`src/whosathere/app/autostart.py`:

```python
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "WhoSatHere"


def autostart_command() -> str:
    return f'"{sys.executable}" -m whosathere run'


def enable_autostart() -> None:
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, VALUE, 0, winreg.REG_SZ, autostart_command())


def disable_autostart() -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, VALUE)
    except FileNotFoundError:
        pass
```

`src/whosathere/app/tray.py`:

```python
import threading

import pystray
from PIL import Image, ImageDraw


def _icon_image(armed: bool) -> Image.Image:
    img = Image.new("RGB", (64, 64), (30, 30, 30))
    d = ImageDraw.Draw(img)
    d.ellipse((12, 12, 52, 52), fill=(220, 60, 60) if armed else (90, 200, 90))
    return img


class Tray:
    def __init__(self, agent, incidents_dir, on_quit):
        self._agent = agent
        self._incidents_dir = incidents_dir
        self._on_quit = on_quit
        self._icon = pystray.Icon(
            "whosathere",
            _icon_image(False),
            "WhoSatHere",
            menu=pystray.Menu(
                pystray.MenuItem("Arm now / Bật canh", lambda: self._agent.arm()),
                pystray.MenuItem("Disarm / Tắt canh", lambda: self._agent.disarm()),
                pystray.MenuItem("Open incidents / Mở log", self._open_incidents),
                pystray.MenuItem("Quit / Thoát", self._quit),
            ),
        )

    def _open_incidents(self):
        import os

        os.startfile(self._incidents_dir)  # noqa: S606 - local dir, user action

    def _quit(self):
        self._icon.stop()
        self._on_quit()

    def refresh(self, armed: bool):
        self._icon.icon = _icon_image(armed)

    def run_detached(self):
        threading.Thread(target=self._icon.run, daemon=True, name="tray").start()
```

`src/whosathere/app/main.py`:

```python
import argparse
import sys
import time

from whosathere.config import app_data_dir, load_config


def cmd_enroll(name: str) -> int:
    from whosathere.capture.camera import Camera
    from whosathere.enroll.store import OwnerStore
    from whosathere.enroll.wizard import run_enrollment
    from whosathere.vision.face import FacePipeline

    camera = Camera()
    n = run_enrollment(name, camera, FacePipeline(), OwnerStore(app_data_dir() / "owners.npz"))
    camera.close()
    print(f"enrolled {n} face samples for '{name}'")
    return 0 if n > 0 else 1


def cmd_set_token(token: str) -> int:
    from whosathere.notify.telegram import set_telegram_token

    set_telegram_token(token)
    print("telegram token stored in Windows Credential Manager")
    return 0


def cmd_calibrate() -> int:
    import numpy as np

    from whosathere.capture.camera import Camera
    from whosathere.enroll.store import OwnerStore
    from whosathere.vision.face import FaceMatcher, FacePipeline

    cfg = load_config()
    matcher = FaceMatcher(OwnerStore(app_data_dir() / "owners.npz").load_all(), cfg.match_threshold)
    camera, pipeline = Camera(), FacePipeline()
    print("Look at the camera. Ctrl+C to stop. / Nhin vao camera. Ctrl+C de dung.")
    try:
        while True:
            frame = camera.read()
            if frame is not None:
                for e in pipeline.embeddings(frame):
                    ok, score = matcher.match(e)
                    print(f"score={score:.3f} owner={ok}")
            time.sleep(1)
    except KeyboardInterrupt:
        camera.close()
    return 0


def cmd_run() -> int:
    from whosathere.app.agent import Agent
    from whosathere.app.tray import Tray
    from whosathere.capture.camera import Camera
    from whosathere.config import Config
    from whosathere.enroll.store import NoOwnersError, OwnerStore
    from whosathere.incident.recorder import IncidentRecorder
    from whosathere.notify.base import Dispatcher
    from whosathere.notify.telegram import TelegramNotifier, get_telegram_token
    from whosathere.notify.webhook import WebhookNotifier
    from whosathere.policy.engine import PolicyEngine, State
    from whosathere.triggers.windows import WindowsSessionTrigger
    from whosathere.vision.face import FaceMatcher, FacePipeline
    from whosathere.vision.gate import MotionGate

    cfg = load_config()
    try:
        owners = OwnerStore(app_data_dir() / "owners.npz").load_all()
    except NoOwnersError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    notifiers = []
    if cfg.telegram.enabled:
        token = get_telegram_token()
        if token:
            notifiers.append(TelegramNotifier(cfg.telegram.chat_id, token))
        else:
            print("warning: telegram enabled but no token; run: whosathere set-telegram-token <TOKEN>", file=sys.stderr)
    if cfg.webhook_url:
        notifiers.append(WebhookNotifier(cfg.webhook_url))

    incidents_dir = app_data_dir() / "incidents"
    agent = Agent(
        config=cfg,
        camera=Camera(),
        pipeline=FacePipeline(),
        matcher=FaceMatcher(owners, cfg.match_threshold),
        gate=MotionGate(),
        policy=PolicyEngine(cfg),
        recorder=IncidentRecorder(incidents_dir, cfg.incident_quota_mb),
        dispatcher=Dispatcher(notifiers),
    )

    trigger = WindowsSessionTrigger()
    trigger.start(on_lock=agent.on_lock, on_unlock=agent.on_unlock)

    running = True

    def quit_():
        nonlocal running
        running = False

    tray = Tray(agent, incidents_dir, on_quit=quit_)
    tray.run_detached()

    while running:
        agent.step()
        tray.refresh(agent.policy.state is not State.DISARMED)
        time.sleep(cfg.frame_interval_s)
    trigger.stop()
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="whosathere", description="A security camera for your computer")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    e = sub.add_parser("enroll")
    e.add_argument("--name", required=True)
    t = sub.add_parser("set-telegram-token")
    t.add_argument("token")
    sub.add_parser("calibrate")
    args = p.parse_args()
    if args.cmd == "run":
        return cmd_run()
    if args.cmd == "enroll":
        return cmd_enroll(args.name)
    if args.cmd == "set-telegram-token":
        return cmd_set_token(args.token)
    if args.cmd == "calibrate":
        return cmd_calibrate()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
```

Also create `src/whosathere/__main__.py`:

```python
from whosathere.app.main import main

raise SystemExit(main())
```

- [ ] **Step 4: Run tests, expect PASS**

Run: `pytest tests/test_autostart.py -v`
Expected: 1 passed

- [ ] **Step 5: Manual E2E on Windows**

1. `whosathere enroll --name anh` — look at camera, expect "enrolled 8 face samples".
2. `whosathere set-telegram-token <token>`; edit `%LOCALAPPDATA%\WhoSatHere\config.yaml` → `telegram: {enabled: true, chat_id: "<id>"}`.
3. `whosathere run` → tray icon appears green.
4. Win+L → icon logic arms. Have someone else (or hold a phone photo of another face) sit in front → within ~10s Telegram receives photo alert; `%LOCALAPPDATA%\WhoSatHere\incidents\<id>\` contains jpgs + timeline.jsonl.
5. Unlock yourself, look at camera → disarms silently, no alert.

- [ ] **Step 6: Commit**

```bash
git add src/whosathere/app src/whosathere/__main__.py tests/test_autostart.py
git commit -m "feat: cli, tray app and autostart"
```

---

### Task 12: Docs (EN + VI), CI, packaging

**Files:**
- Create: `README.md` (English, structure below)
- Create: `README.vi.md` (Vietnamese, same structure)
- Create: `docs/testing.md` (manual E2E checklist from Task 11 Step 5)
- Create: `LICENSE` (MIT)
- Create: `.github/workflows/ci.yml`
- Create: `packaging/whosathere.spec` (PyInstaller onedir)

**Interfaces:**
- Consumes: CLI commands from Task 11.

- [ ] **Step 1: Write READMEs**

Both files share this structure; `README.md` in English, `README.vi.md` in Vietnamese, each starting with a language switch line: `**English** | [Tiếng Việt](README.vi.md)` (and mirrored).

Sections: What is WhoSatHere (tagline: *A security camera for your computer*); How it works (arm on lock → motion → face match → evidence + alert, state diagram from spec); Install (`pip install whosathere` / installer); Quick start (enroll → set-telegram-token → run); Configuration table (every `Config` field, default, meaning); Privacy & Ethics (local-first, embeddings only, webcam LED stays honest, "use only on machines you own or administer; comply with local recording laws"); Limitations (no liveness detection — a printed photo can fool it; admin attacker can kill the process; detection & deterrence, not access control); Roadmap (macOS/Linux, failed-password trigger, liveness, more notifiers); Contributing; License MIT.

- [ ] **Step 2: Write CI**

`.github/workflows/ci.yml`:

```yaml
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e .[dev]
      - run: pytest -v
```

- [ ] **Step 3: Write PyInstaller spec**

`packaging/whosathere.spec`:

```python
# PyInstaller onedir build: pyinstaller packaging/whosathere.spec
a = Analysis(
    ["../src/whosathere/__main__.py"],
    pathex=["../src"],
    hiddenimports=["pystray._win32", "keyring.backends.Windows"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, name="whosathere", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="whosathere")
```

- [ ] **Step 4: Verify**

Run: `pytest -v` (all pass) and push branch → GitHub Actions green.
Run: `pip install pyinstaller && pyinstaller packaging/whosathere.spec` → `dist/whosathere/whosathere.exe` launches tray.

- [ ] **Step 5: Commit**

```bash
git add README.md README.vi.md docs/testing.md LICENSE .github packaging
git commit -m "docs: bilingual readme, ci and packaging"
```

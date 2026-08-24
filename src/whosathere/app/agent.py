import logging
import threading
import time
from typing import Callable

import cv2
import numpy as np

from whosathere.capture.screen import ScreenshotError, active_window_title, grab_screenshot
from whosathere.config import Config, device_label
from whosathere.incident.recorder import Incident, IncidentRecorder
from whosathere.notify.base import Alert, Dispatcher
from whosathere.policy.engine import Action, Observation, PolicyEngine, State

log = logging.getLogger(__name__)

# While armed, classify faces at least this often even with zero motion.
# The motion gate alone missed a real intruder: sitting down produces only
# ~2-4s of frame diff, then a still person generates no "changed" frames and
# was never classified again, so suspect_frames was never reached.
OBSERVE_HEARTBEAT_S = 3.0

# Evidence-capture decay inside an incident: (incident_age_limit_s, interval_s).
# Dense at first -- the identifying shots -- then sparse: photo #25 of someone
# sitting still is near-identical to #24, so past the first minutes one frame
# a minute proves continued presence just as well. Unthrottled capture (one
# photo per step) measured 25 photos for a 30-second sit; an hour would be
# ~2400 photos plus ~720 full-screen captures.
CAPTURE_DECAY = ((30.0, 5.0), (300.0, 10.0), (float("inf"), 60.0))

# How often a running incident re-checks disk usage (trims old closed
# incidents, stops capture if this incident alone blows the quota).
QUOTA_CHECK_INTERVAL_S = 60.0


def _decay_interval(age_s: float) -> float:
    for limit, interval in CAPTURE_DECAY:
        if age_s < limit:
            return interval
    return CAPTURE_DECAY[-1][1]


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
        self._device = device_label(config)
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
        self.camera_ok: bool = True
        self._incident_mode = "webcam"
        self._incident_started = 0.0
        self._last_webcam: float | None = None
        self._last_screenshot: float | None = None
        self._quota_check_at: float | None = None
        self._capture_stopped = False
        self._alert_sent = False
        self._alert_retry_at: float | None = None
        self._alert_thread: threading.Thread | None = None
        self._last_observed: float | None = None
        self._lock = threading.RLock()

    # -- external events ----------------------------------------------------
    def on_lock(self) -> None:
        with self._lock:
            self._execute(self.policy.on_lock())

    def on_unlock(self) -> None:
        with self._lock:
            self._execute(self.policy.on_unlock())

    def arm(self) -> None:
        with self._lock:
            self._execute(self.policy.on_manual_arm())

    def disarm(self) -> None:
        with self._lock:
            self._execute(self.policy.on_manual_disarm())

    def set_matcher(self, matcher) -> None:
        """Swap the face matcher (e.g. after faces are added/removed via the
        faces manager). Thread-safe: takes the same lock step()/on_lock()/etc
        use, so it can be called from the tray's GUI thread while the agent
        loop is running.
        """
        with self._lock:
            self._matcher = matcher

    # -- main loop iteration -------------------------------------------------
    def step(self) -> None:
        with self._lock:
            self._execute(self.policy.tick())
            if self.policy.state is State.DISARMED:
                self._camera.close()
                return
            frame = self._camera.read()
            if frame is None:
                if self.camera_ok:
                    self.camera_ok = False
                    log.warning("camera unavailable")
                self._camera_lost()
                return
            if not self.camera_ok:
                self.camera_ok = True
                log.info("camera recovered")
            now = self._clock()
            heartbeat_due = (
                self._last_observed is None
                or now - self._last_observed >= OBSERVE_HEARTBEAT_S
            )
            if self._gate.changed(frame) or heartbeat_due:
                self._last_observed = now
                obs = self._observe(frame)
                if obs is not Observation.NO_FACE:
                    log.info(
                        "observation: %s (state=%s)", obs.name, self.policy.state.name
                    )
                self._execute(self.policy.on_observation(obs))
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

    def _execute(self, actions: list[Action]) -> None:
        for a in actions:
            if a in (Action.START_INCIDENT_WEBCAM, Action.START_INCIDENT_FULL):
                self._incident_mode = "full" if a is Action.START_INCIDENT_FULL else "webcam"
                self.current_incident = self._recorder.start(mode=self._incident_mode)
                self._incident_started = self._clock()
                self._last_webcam = None
                self._quota_check_at = None
                self._capture_stopped = False
                self._alert_sent = False
                self._alert_retry_at = None
                self._last_screenshot = None
            elif a is Action.UPGRADE_INCIDENT_FULL:
                self._incident_mode = "full"
                self._last_screenshot = None
                self._alert_sent = False
                self._alert_retry_at = None
                if self.current_incident:
                    self.current_incident.log("session_unlocked")
            elif a is Action.STOP_INCIDENT and self.current_incident:
                self.current_incident.close()
                self.current_incident = None
                self._recorder.enforce_quota()

    def _dispatch_alert_async(self, inc: Incident, alert: Alert) -> None:
        def worker() -> None:
            try:
                results = self._dispatcher.dispatch(alert)
                inc.log("alert_dispatch", results=results)
                if results and not any(results.values()):
                    # Every notifier failed: un-latch the alert gate so the next
                    # step retries instead of silencing this incident forever.
                    with self._lock:
                        if self.current_incident is inc:
                            self._alert_sent = False
                            self._alert_retry_at = self._clock() + 30.0
            except Exception:
                log.exception("alert dispatch worker failed")

        t = threading.Thread(target=worker, daemon=True, name="alert-dispatch")
        self._alert_thread = t
        t.start()

    def _record(self, frame: np.ndarray) -> None:
        inc = self.current_incident
        assert inc is not None
        now = self._clock()
        age = now - self._incident_started
        self._check_quota(inc, now)
        if not self._capture_stopped and (
            self._last_webcam is None or now - self._last_webcam >= _decay_interval(age)
        ):
            self._last_webcam = now
            inc.add_webcam(frame)
        if not self._alert_sent and (self._alert_retry_at is None or now >= self._alert_retry_at):
            self._alert_sent = True
            ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
            alert = Alert(
                title=f"WhoSatHere [{self._device}]: stranger detected",
                body=f"mode={self._incident_mode} incident={inc.id}",
                photo_jpeg=jpeg.tobytes() if ok else None,
            )
            # Dispatch off the agent lock: notifier HTTP calls (with retries)
            # can take up to ~66s and must never block step()/on_lock/etc.
            self._dispatch_alert_async(inc, alert)
        if self._incident_mode == "full" and not self._capture_stopped:
            interval = max(self._cfg.screenshot_interval_s, _decay_interval(age))
            if self._last_screenshot is None or now - self._last_screenshot >= interval:
                self._last_screenshot = now
                try:
                    inc.add_screenshot(self._screenshot())
                    inc.log("active_window", title=self._window())
                except ScreenshotError as e:
                    inc.log("screenshot_failed", error=str(e))

    def _check_quota(self, inc: Incident, now: float) -> None:
        """Mid-incident disk guard. enforce_quota() at incident close is not
        enough: it skips the active incident, so one long incident could fill
        the disk. Every minute, trim old closed incidents and -- if this
        incident alone is over quota -- stop writing evidence (the timeline
        and alerts keep going; they're bytes, not megabytes)."""
        if self._quota_check_at is not None and now < self._quota_check_at:
            return
        self._quota_check_at = now + QUOTA_CHECK_INTERVAL_S
        try:
            self._recorder.enforce_quota()
            if not self._capture_stopped and self._recorder.over_quota(inc.dir):
                self._capture_stopped = True
                inc.log("capture_stopped_quota")
                log.warning(
                    "incident %s exceeds the disk quota; evidence capture stopped", inc.id
                )
        except OSError:
            log.exception("quota check failed")

    def _camera_lost(self) -> None:
        if self.policy.state in (State.ARMED, State.INCIDENT) and self.current_incident:
            self.current_incident.log("camera_lost")

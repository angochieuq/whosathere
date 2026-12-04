import logging
import time
from collections import deque
from enum import Enum, auto
from typing import Callable

from whosathere.config import Config

log = logging.getLogger(__name__)


class State(Enum):
    DISARMED = auto()
    ARMED = auto()
    GRACE = auto()
    INCIDENT = auto()


# NO_FACE is informational; policy acts only on OWNER/STRANGER (agent uses it for pacing).
class Observation(Enum):
    OWNER = auto()
    STRANGER = auto()
    NO_FACE = auto()


class Action(Enum):
    START_INCIDENT_WEBCAM = auto()
    START_INCIDENT_FULL = auto()
    UPGRADE_INCIDENT_FULL = auto()
    STOP_INCIDENT = auto()


class PolicyEngine:
    def __init__(self, config: Config, clock: Callable[[], float] = time.monotonic):
        self._cfg = config
        self._clock = clock
        self._state = State.DISARMED
        self._stranger_times: deque[float] = deque()
        # Start of the current stranger visit; a gap over suspect_window_s starts a new one.
        self._seen_since: float | None = None
        self._grace_started = 0.0
        # Consecutive OWNER observations while in INCIDENT. Two in a row end
        # the incident and disarm: the owner is back, stop photographing them.
        # (One alone could be a matcher blip on the intruder's face.)
        self._owner_streak = 0

    @property
    def state(self) -> State:
        return self._state

    def on_lock(self) -> list[Action]:
        if self._state is State.GRACE:
            # Locking again during the grace window means nobody is actively
            # using the unlocked session anymore; go straight back to ARMED
            # instead of leaving a stale grace timer running (which would
            # otherwise fire a false incident once it expires).
            self._enter(State.ARMED)
        elif self._cfg.arm_on_lock and self._state is State.DISARMED:
            self._enter(State.ARMED)
        return []

    def on_unlock(self) -> list[Action]:
        if self._state is State.ARMED:
            self._enter(State.GRACE)
            self._grace_started = self._clock()
        elif self._state is State.INCIDENT:
            # A fresh unlock during an active incident means a stranger
            # unlocked the session mid-incident; upgrade to full evidence
            # capture (screenshots + active window) without leaving INCIDENT.
            return [Action.UPGRADE_INCIDENT_FULL]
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
                last = self._stranger_times[-1] if self._stranger_times else None
                if last is None or now - last > self._cfg.suspect_window_s:
                    self._seen_since = now
                self._stranger_times.append(now)
                self._trim(now)
                if (
                    len(self._stranger_times) >= self._cfg.suspect_frames
                    and now - self._seen_since >= self._cfg.min_presence_s
                ):
                    self._enter(State.INCIDENT)
                    return [Action.START_INCIDENT_WEBCAM]
            elif obs is Observation.OWNER:
                self._stranger_times.clear()
                self._seen_since = None
        elif self._state is State.GRACE:
            if obs is Observation.OWNER:
                self._enter(State.DISARMED)
            elif obs is Observation.STRANGER:
                self._enter(State.INCIDENT)
                return [Action.START_INCIDENT_FULL]
        elif self._state is State.INCIDENT:
            if obs is Observation.OWNER:
                self._owner_streak += 1
                if self._owner_streak >= 2:
                    self._enter(State.DISARMED)
                    return [Action.STOP_INCIDENT]
            elif obs is Observation.STRANGER:
                self._owner_streak = 0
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
        if state is not self._state:
            log.info("state: %s -> %s", self._state.name, state.name)
        self._state = state
        self._stranger_times.clear()
        self._seen_since = None
        self._owner_streak = 0

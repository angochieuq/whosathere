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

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


def test_arm_on_lock_false_does_not_arm():
    eng = PolicyEngine(Config(arm_on_lock=False), clock=FakeClock())
    eng.on_lock()
    assert eng.state is State.DISARMED


def test_lock_while_armed_or_incident_is_noop():
    eng, clock = make_engine()
    eng.on_lock()
    assert eng.state is State.ARMED
    assert eng.on_lock() == []
    assert eng.state is State.ARMED
    # Drive to INCIDENT via 3 stranger observations
    eng.on_observation(Observation.STRANGER)
    clock.t += 2
    eng.on_observation(Observation.STRANGER)
    clock.t += 2
    eng.on_observation(Observation.STRANGER)
    assert eng.state is State.INCIDENT
    assert eng.on_lock() == []
    assert eng.state is State.INCIDENT


def test_manual_disarm_without_incident_returns_no_actions():
    eng, _ = make_engine()
    eng.on_lock()
    assert eng.state is State.ARMED
    assert eng.on_manual_disarm() == []
    assert eng.state is State.DISARMED


def test_observations_ignored_while_disarmed():
    eng, _ = make_engine()
    assert eng.state is State.DISARMED
    assert eng.on_observation(Observation.STRANGER) == []
    assert eng.on_observation(Observation.STRANGER) == []
    assert eng.on_observation(Observation.STRANGER) == []
    assert eng.state is State.DISARMED


def test_no_face_observation_is_noop_while_armed():
    eng, _ = make_engine()
    eng.on_lock()
    assert eng.state is State.ARMED
    assert eng.on_observation(Observation.NO_FACE) == []
    assert eng.state is State.ARMED


def test_unlock_during_incident_upgrades_to_full_and_stays_incident():
    eng, clock = make_engine()
    eng.on_lock()
    eng.on_observation(Observation.STRANGER)
    clock.t += 2
    eng.on_observation(Observation.STRANGER)
    clock.t += 2
    assert eng.on_observation(Observation.STRANGER) == [Action.START_INCIDENT_WEBCAM]
    assert eng.state is State.INCIDENT
    assert eng.on_unlock() == [Action.UPGRADE_INCIDENT_FULL]
    assert eng.state is State.INCIDENT


def test_lock_during_grace_returns_to_armed_and_defuses_grace_timer():
    eng, clock = make_engine()
    eng.on_lock()
    eng.on_unlock()
    assert eng.state is State.GRACE
    assert eng.on_lock() == []
    assert eng.state is State.ARMED
    # tick well past grace_period_s: no incident should fire since the stale
    # grace timer was defused by re-locking.
    clock.t += 61
    assert eng.tick() == []
    assert eng.state is State.ARMED


def test_owner_seen_during_incident_ends_it():
    """Regression: the owner sat back down during an incident and the app
    kept snapping photos of them for minutes. Two consecutive OWNER
    observations must close the incident and disarm."""
    cfg = Config()
    clock = FakeClock()
    p = PolicyEngine(cfg, clock=clock)
    p.on_manual_arm()
    for _ in range(cfg.suspect_frames):
        p.on_observation(Observation.STRANGER)
    assert p.state is State.INCIDENT

    assert p.on_observation(Observation.OWNER) == []      # 1st owner frame: not yet
    assert p.state is State.INCIDENT
    actions = p.on_observation(Observation.OWNER)          # 2nd consecutive: close
    assert Action.STOP_INCIDENT in actions
    assert p.state is State.DISARMED


def test_stranger_resets_owner_streak_during_incident():
    cfg = Config()
    p = PolicyEngine(cfg, clock=FakeClock())
    p.on_manual_arm()
    for _ in range(cfg.suspect_frames):
        p.on_observation(Observation.STRANGER)
    assert p.state is State.INCIDENT

    p.on_observation(Observation.OWNER)
    p.on_observation(Observation.STRANGER)  # matcher blip or the intruder again
    p.on_observation(Observation.OWNER)     # streak restarted: still only 1
    assert p.state is State.INCIDENT
    p.on_observation(Observation.OWNER)
    assert p.state is State.DISARMED


def test_min_presence_ignores_passerby_but_catches_sitter():
    clock = FakeClock()
    eng = PolicyEngine(Config(min_presence_s=15), clock=clock)
    eng.on_lock()
    for _ in range(3):  # walks past: 3 frames over 3s, then gone
        assert eng.on_observation(Observation.STRANGER) == []
        clock.t += 1.5
    clock.t += 30  # gap > suspect_window_s: next sighting is a new visit
    actions = []
    for _ in range(12):  # sits down: seen every 1.5s
        actions = eng.on_observation(Observation.STRANGER)
        if actions:
            break
        clock.t += 1.5
    assert actions == [Action.START_INCIDENT_WEBCAM]
    assert clock.t - 1000.0 - 4.5 - 30 >= 15

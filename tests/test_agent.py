import json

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
        self.closed = False

    def read(self):
        return self.frame

    def close(self):
        self.closed = True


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


class AlwaysFailNotifier:
    name = "fail"

    def __init__(self):
        self.calls = 0

    def send(self, alert: Alert):
        self.calls += 1
        raise RuntimeError("boom")


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class NeverMotion:
    def changed(self, frame):
        return False


def make_agent(tmp_path, gate=None, quota_mb=500, device_name=""):
    cfg = Config(device_name=device_name)
    clock = FakeClock()
    pipeline = FakePipeline()
    spy = SpyNotifier()
    agent = Agent(
        config=cfg,
        camera=FakeCamera(),
        pipeline=pipeline,
        matcher=FakeMatcher(),
        gate=gate if gate is not None else AlwaysMotion(),
        policy=PolicyEngine(cfg, clock=clock),
        recorder=IncidentRecorder(tmp_path, quota_mb=quota_mb),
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
    # Alert dispatch happens off-thread now (I1/I2); join before asserting.
    assert agent._alert_thread is not None
    agent._alert_thread.join(timeout=5)
    assert len(spy.alerts) == 1
    assert spy.alerts[0].photo_jpeg is not None
    assert agent.current_incident is not None
    assert agent._alert_sent is True


def test_alert_title_names_the_machine(tmp_path):
    """Two installs can share one Telegram bot/chat, so every alert has to say
    which machine it came from."""
    agent, pipeline, spy, clock = make_agent(tmp_path, device_name="PC HOME")
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    assert agent._alert_thread is not None
    agent._alert_thread.join(timeout=5)
    assert spy.alerts[0].title == "WhoSatHere [PC HOME]: stranger detected"


def test_alert_title_falls_back_to_hostname(tmp_path):
    import socket

    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    assert agent._alert_thread is not None
    agent._alert_thread.join(timeout=5)
    assert spy.alerts[0].title == f"WhoSatHere [{socket.gethostname()}]: stranger detected"


def test_full_mode_records_screenshots(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    agent.on_unlock()  # GRACE
    pipeline.result = [STRANGER]
    agent.step()  # stranger in grace -> full incident
    clock.t += 6
    agent.step()
    files = list(agent.current_incident.dir.iterdir())
    assert any(f.name.startswith("screen_") for f in files)  # screenshot saved
    assert any(f.name.startswith("webcam_") for f in files)  # webcam saved


def test_disarm_closes_incident(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.arm()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    agent.disarm()
    assert agent.current_incident is None


def test_incident_start_records_frame_exactly_once(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    jpgs = [f for f in agent.current_incident.dir.iterdir() if f.suffix == ".jpg"]
    # steps 1-2 are ARMED and below suspect_frames threshold (no incident yet, no jpg).
    # step 3 crosses the threshold: _execute starts the incident (no recording),
    # then step()'s trailing block records the frame exactly once.
    assert len(jpgs) == 1


def test_new_incident_screenshots_immediately_after_previous(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    # incident 1: full mode via GRACE + STRANGER observation, screenshot at t=0
    agent.on_lock()
    agent.on_unlock()
    pipeline.result = [STRANGER]
    agent.step()  # full incident, first screenshot
    first_dir = agent.current_incident.dir
    agent.disarm()  # closes incident 1
    clock.t += 1  # less than screenshot_interval_s
    # incident 2: full mode again, must screenshot despite recent previous screenshot
    agent.on_lock()
    agent.on_unlock()
    agent.step()
    second_dir = agent.current_incident.dir
    assert second_dir != first_dir
    assert any(f.name.startswith("screen_") for f in second_dir.iterdir())


def test_camera_loss_sets_camera_ok_false_and_recovers(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    assert agent.camera_ok is True
    agent._camera.frame = None
    agent.step()
    assert agent.camera_ok is False
    agent._camera.frame = np.zeros((48, 64, 3), np.uint8)
    agent.step()
    assert agent.camera_ok is True


def test_camera_loss_while_disarmed_keeps_camera_ok(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent._camera.frame = None
    agent.step()  # DISARMED -> step returns before reading camera
    assert agent.camera_ok is True


def test_concurrent_disarm_during_steps_does_not_crash(tmp_path):
    import threading

    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    pipeline.result = [STRANGER]
    stop = threading.Event()

    def hammer():
        while not stop.is_set():
            agent.disarm()
            agent.arm()

    t = threading.Thread(target=hammer, daemon=True)
    t.start()
    try:
        for _ in range(200):
            agent.step()
            clock.t += 2
    finally:
        stop.set()
        t.join(timeout=5)
    # no assertion needed beyond "no exception"; sanity: state is a valid State
    from whosathere.policy.engine import State

    assert agent.policy.state in State


def test_stranger_unlock_during_incident_upgrades_to_full_mode(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    assert agent.policy.state is State.INCIDENT
    assert agent._incident_mode == "webcam"

    agent.on_unlock()
    assert agent.policy.state is State.INCIDENT
    assert agent._incident_mode == "full"

    clock.t += 1
    agent.step()

    files = list(agent.current_incident.dir.iterdir())
    assert any(f.name.startswith("screen_") for f in files)
    lines = [
        json.loads(line)
        for line in (agent.current_incident.dir / "timeline.jsonl").read_text().splitlines()
    ]
    events = [line["event"] for line in lines]
    assert "session_unlocked" in events


def test_disarmed_step_closes_camera(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.arm()
    agent.step()
    assert agent._camera.closed is False
    agent.disarm()
    agent.step()
    assert agent._camera.closed is True


def test_alert_dispatch_failure_unlatches_and_retries_after_window(tmp_path):
    cfg = Config()
    clock = FakeClock()
    pipeline = FakePipeline()
    fail_notifier = AlwaysFailNotifier()
    agent = Agent(
        config=cfg,
        camera=FakeCamera(),
        pipeline=pipeline,
        matcher=FakeMatcher(),
        gate=AlwaysMotion(),
        policy=PolicyEngine(cfg, clock=clock),
        recorder=IncidentRecorder(tmp_path, quota_mb=500),
        dispatcher=Dispatcher([fail_notifier], retries=1, delay_s=0),
        screenshot_fn=lambda: b"\x89PNGfake",
        window_fn=lambda: "notepad.exe",
        clock=clock,
    )
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2

    assert agent._alert_thread is not None
    agent._alert_thread.join(timeout=5)
    # All notifiers failed: gate re-opens instead of silencing the incident.
    assert agent._alert_sent is False
    assert agent._alert_retry_at == clock.t + 30.0
    first_call_count = fail_notifier.calls

    # Before the retry window elapses, stepping again must not re-attempt.
    agent.step()
    assert fail_notifier.calls == first_call_count

    # Advance past the retry window: next step attempts again.
    clock.t += 31
    agent.step()
    assert agent._alert_thread is not None
    agent._alert_thread.join(timeout=5)
    assert fail_notifier.calls > first_call_count
    assert agent._alert_sent is False


def test_alert_dispatch_success_keeps_alert_sent_true(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    assert agent._alert_thread is not None
    agent._alert_thread.join(timeout=5)
    assert agent._alert_sent is True
    assert agent._alert_retry_at is None
    assert len(spy.alerts) == 1

    # Further steps must not send a second alert.
    agent.step()
    clock.t += 2
    agent._alert_thread.join(timeout=5) if agent._alert_thread else None
    assert len(spy.alerts) == 1


def test_set_matcher_swaps_matcher_mid_run(tmp_path):
    """A face added/removed via the faces manager while the agent is running
    should take effect on the very next step() once set_matcher() swaps the
    matcher in -- no restart required."""
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    pipeline.result = [OWNER]

    # Before the swap, the original FakeMatcher recognizes OWNER: stays
    # silent, no incident.
    agent.step()
    clock.t += 2
    assert agent.policy.state is State.ARMED
    assert agent.current_incident is None

    # Swap in a matcher that no longer recognizes anyone as the owner (e.g.
    # the owner's only enrolled face was just removed via the faces
    # manager). The same OWNER embedding must now classify as STRANGER.
    class AllStrangerMatcher:
        def match(self, e):
            return False, 0.0

    agent.set_matcher(AllStrangerMatcher())

    for _ in range(3):
        agent.step()
        clock.t += 2

    assert agent.policy.state is State.INCIDENT
    assert agent.current_incident is not None


def test_incident_upgrade_to_full_sends_second_alert(tmp_path):
    agent, pipeline, spy, clock = make_agent(tmp_path)
    # Lock and trigger incident with 3 stranger steps
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    assert agent.policy.state is State.INCIDENT
    assert agent._incident_mode == "webcam"
    # First alert dispatched; join to ensure it completes
    assert agent._alert_thread is not None
    agent._alert_thread.join(timeout=5)
    assert len(spy.alerts) == 1
    assert "mode=webcam" in spy.alerts[0].body

    # Unlock upgrades to full mode and should trigger a second alert
    agent.on_unlock()
    assert agent._incident_mode == "full"
    assert agent._alert_sent is False  # Alert gate reset for re-alert
    # One more step to trigger the new alert
    clock.t += 2
    agent.step()
    # Join the new alert dispatch thread
    assert agent._alert_thread is not None
    agent._alert_thread.join(timeout=5)
    # Verify exactly 2 alerts were sent
    assert len(spy.alerts) == 2
    assert "mode=full" in spy.alerts[1].body


def _drive_to_incident(agent, pipeline, clock):
    """Arm and feed STRANGER until INCIDENT starts. Leaves clock at the
    incident's first recorded frame."""
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(3):
        agent.step()
        clock.t += 2
    clock.t -= 2  # undo the trailing advance; incident started on last step
    assert agent.policy.state is State.INCIDENT


def _webcam_count(agent):
    return sum(1 for f in agent.current_incident.dir.iterdir() if f.name.startswith("webcam_"))


def _screen_count(agent):
    return sum(1 for f in agent.current_incident.dir.iterdir() if f.name.startswith("screen_"))


def test_webcam_photos_dense_only_in_first_30s(tmp_path):
    """First 30s of an incident capture densely (identify the person); a
    30s sit-down must not produce 20+ near-identical photos."""
    agent, pipeline, spy, clock = make_agent(tmp_path)
    _drive_to_incident(agent, pipeline, clock)
    start = clock.t
    while clock.t - start < 30:
        clock.t += 1.5
        agent.step()
    n = _webcam_count(agent)
    assert 4 <= n <= 8, n  # ~every 5s, not every 1.5s


def test_webcam_photos_decay_over_long_incident(tmp_path):
    """1-hour incident: 5s cadence for 30s, 10s until 5min, 60s after.
    Old behaviour was one photo per step (~2400/h)."""
    agent, pipeline, spy, clock = make_agent(tmp_path)
    _drive_to_incident(agent, pipeline, clock)
    start = clock.t
    while clock.t - start < 3600:
        clock.t += 1.5
        agent.step()
    n = _webcam_count(agent)
    assert 60 <= n <= 110, n


def test_screenshots_decay_over_long_incident(tmp_path):
    """Screenshots follow the same decay (old: fixed 5s -> 720 PNG/h)."""
    agent, pipeline, spy, clock = make_agent(tmp_path)
    agent.on_lock()
    agent.on_unlock()  # GRACE
    pipeline.result = [STRANGER]
    agent.step()  # full incident
    start = clock.t
    while clock.t - start < 600:
        clock.t += 1.5
        agent.step()
    n = _screen_count(agent)
    # old behaviour: 120 in 10 minutes; decay: ~7 + ~27 + ~5
    assert n <= 45, n


def test_capture_stops_when_incident_exceeds_quota(tmp_path):
    """Disk must never fill unboundedly: once the active incident alone
    exceeds the quota, stop writing evidence (timeline + alerts continue)."""
    agent, pipeline, spy, clock = make_agent(tmp_path, quota_mb=0)
    _drive_to_incident(agent, pipeline, clock)
    # run past two quota checks
    start = clock.t
    while clock.t - start < 130:
        clock.t += 1.5
        agent.step()
    frozen = _webcam_count(agent)
    while clock.t - start < 260:
        clock.t += 1.5
        agent.step()
    assert _webcam_count(agent) == frozen  # no growth after stop
    timeline = (agent.current_incident.dir / "timeline.jsonl").read_text()
    assert "capture_stopped_quota" in timeline


def test_quota_trims_old_incidents_during_long_incident(tmp_path):
    """Old *closed* incidents get trimmed while a long incident runs --
    previously quota only ran at incident close."""
    old = tmp_path / "20200101_000000_dead00"
    old.mkdir()
    (old / "webcam_0001.jpg").write_bytes(b"x" * 800_000)
    agent, pipeline, spy, clock = make_agent(tmp_path, quota_mb=0)
    _drive_to_incident(agent, pipeline, clock)
    clock.t += 61
    agent.step()
    assert not old.exists()


def test_still_stranger_fires_incident_without_motion(tmp_path):
    """Regression: a stranger who sits still after sitting down must still be
    detected. The motion gate never fires here; the observe-heartbeat must
    classify frames anyway (real-world failure: locked-PC test captured 2.5
    minutes of camera but never raised an incident)."""
    agent, pipeline, spy, clock = make_agent(tmp_path, gate=NeverMotion())
    agent.on_lock()
    pipeline.result = [STRANGER]
    for _ in range(8):  # 8 steps x 1.5s = 12s of a perfectly still stranger
        agent.step()
        clock.t += 1.5
    assert agent.policy.state is State.INCIDENT


def test_heartbeat_does_not_observe_every_frame(tmp_path):
    """The gate still saves CPU: with no motion, observation runs on the
    heartbeat cadence, not on every single frame."""
    calls = []

    class CountingPipeline:
        def embeddings(self, frame):
            calls.append(clock.t)
            return [OWNER]

    agent, pipeline, spy, clock = make_agent(tmp_path, gate=NeverMotion())
    agent._pipeline = CountingPipeline()
    agent.on_lock()
    for _ in range(9):  # 13.5s armed
        agent.step()
        clock.t += 1.5
    assert 1 <= len(calls) <= 6  # ~every 3s, not all 9 frames

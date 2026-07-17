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
    assert any(f.suffix == ".png" for f in second_dir.iterdir())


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

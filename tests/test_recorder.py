import json

import numpy as np

from whosathere.incident.recorder import IncidentRecorder


def frame():
    return np.zeros((48, 64, 3), dtype=np.uint8)


def test_incident_records_evidence(tmp_path):
    rec = IncidentRecorder(tmp_path, quota_mb=500)
    inc = rec.start(mode="webcam")
    p1 = inc.add_webcam(frame())
    p2 = inc.add_screenshot(b"\xff\xd8\xfffake")
    inc.log("stranger_detected", score=0.12)
    inc.close()
    assert p1.exists() and p1.suffix == ".jpg" and p1.name.startswith("webcam_")
    assert p2.exists() and p2.suffix == ".jpg" and p2.name.startswith("screen_")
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


def test_quota_skips_active_incident(tmp_path):
    rec = IncidentRecorder(tmp_path, quota_mb=0)
    live = rec.start(mode="webcam")
    live.add_screenshot(b"x" * 10_000)
    rec.enforce_quota()
    assert live.dir.exists()  # active incident never deleted
    live.close()
    rec.enforce_quota()
    assert not live.dir.exists()


def test_quota_keeps_newest_when_it_fits(tmp_path):
    rec = IncidentRecorder(tmp_path, quota_mb=1)  # 1 MB quota
    a = rec.start(mode="webcam")
    a.add_screenshot(b"x" * 800_000)
    a.close()
    b = rec.start(mode="webcam")
    b.add_screenshot(b"x" * 800_000)
    b.close()
    rec.enforce_quota()
    assert not a.dir.exists()
    assert b.dir.exists()


def test_over_quota_reports_single_dir_size(tmp_path):
    rec = IncidentRecorder(tmp_path, quota_mb=1)
    inc = rec.start(mode="webcam")
    assert rec.over_quota(inc.dir) is False
    inc.add_screenshot(b"x" * 2_000_000)
    assert rec.over_quota(inc.dir) is True


def test_webcam_write_failure_logged(tmp_path, monkeypatch):
    import json

    import cv2

    monkeypatch.setattr(cv2, "imwrite", lambda *a, **k: False)
    rec = IncidentRecorder(tmp_path, quota_mb=500)
    inc = rec.start(mode="webcam")
    inc.add_webcam(frame())
    lines = [json.loads(l) for l in (inc.dir / "timeline.jsonl").read_text().splitlines()]
    assert any(l["event"] == "webcam_write_failed" for l in lines)
    assert not any(l["event"] == "webcam_photo" for l in lines)

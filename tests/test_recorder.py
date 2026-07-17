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

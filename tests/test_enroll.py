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


def test_save_leaves_no_tmp_file(tmp_path):
    s = OwnerStore(tmp_path / "owners.npz")
    s.save("anh", [unit(1)])
    s.save("anh", [unit(2)])
    assert s.load_all().shape == (2, 512)
    assert list(tmp_path.glob("*.tmp")) == []


def test_remove_existing_name_returns_true_and_drops_it(tmp_path):
    s = OwnerStore(tmp_path / "owners.npz")
    s.save("anh", [unit(1)])
    s.save("vo", [unit(2)])
    assert s.remove("anh") is True
    assert s.names() == ["vo"]
    assert s.load_all().shape == (1, 512)
    assert list(tmp_path.glob("*.tmp")) == []


def test_remove_missing_name_returns_false(tmp_path):
    s = OwnerStore(tmp_path / "owners.npz")
    s.save("anh", [unit(1)])
    assert s.remove("nobody") is False
    assert s.names() == ["anh"]


def test_remove_missing_name_on_empty_store_returns_false(tmp_path):
    s = OwnerStore(tmp_path / "owners.npz")
    assert s.remove("nobody") is False


def test_remove_last_name_then_load_all_raises(tmp_path):
    s = OwnerStore(tmp_path / "owners.npz")
    s.save("anh", [unit(1)])
    assert s.remove("anh") is True
    with pytest.raises(NoOwnersError):
        s.load_all()


def test_counts_reports_sample_count_per_name(tmp_path):
    s = OwnerStore(tmp_path / "owners.npz")
    s.save("anh", [unit(1), unit(2)])
    s.save("vo", [unit(3)])
    assert s.counts() == {"anh": 2, "vo": 1}

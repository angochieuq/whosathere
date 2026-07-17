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

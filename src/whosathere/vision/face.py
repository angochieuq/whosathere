import numpy as np


class FaceMatcher:
    def __init__(self, owner_embeddings: np.ndarray, threshold: float):
        if owner_embeddings.ndim != 2:
            raise ValueError("owner_embeddings must be (n, 512)")
        norms = np.linalg.norm(owner_embeddings, axis=1, keepdims=True)
        self._owners = owner_embeddings / norms
        self._threshold = threshold

    def match(self, embedding: np.ndarray) -> tuple[bool, float]:
        e = embedding / np.linalg.norm(embedding)
        score = float(np.max(self._owners @ e))
        return score >= self._threshold, score


class FacePipeline:
    """Detect faces and produce 512-d normalized embeddings. Heavy import kept lazy."""

    def __init__(self):
        from insightface.app import FaceAnalysis

        self._app = FaceAnalysis(name="buffalo_sc", providers=["CPUExecutionProvider"])
        self._app.prepare(ctx_id=0, det_size=(640, 640))

    def embeddings(self, frame_bgr: np.ndarray) -> list[np.ndarray]:
        return [f.normed_embedding for f in self._app.get(frame_bgr)]

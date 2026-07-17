import time


def run_enrollment(name: str, camera, pipeline, store, shots: int = 8) -> int:
    """Capture frames until `shots` single-face frames collected; save embeddings."""
    collected = []
    while len(collected) < shots:
        frame = camera.read()
        if frame is None:
            break
        embs = pipeline.embeddings(frame)
        if len(embs) == 1:
            collected.append(embs[0])
            print(f"[whosathere] captured {len(collected)}/{shots}")
        time.sleep(0)  # yield; real camera paces itself
    if collected:
        store.save(name, collected)
    return len(collected)

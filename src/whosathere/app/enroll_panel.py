"""Reusable tkinter widget: live camera preview + face-enrollment scan flow.

This is the "page 2" logic that used to live only inside setup_wizard.py,
factored out so both the first-run wizard and the faces manager's "Add
face"/"Re-enroll" dialog (faces_gui.py) can use the exact same camera-error
handling (including the privacy-settings button) and EnrollCollector scan
loop instead of two copies drifting apart.

tkinter/PIL/cv2 are only touched when this module is imported, which only
ever happens from inside run_setup_wizard()/run_faces_manager() -- never at
module load time -- so headless CI (which imports whosathere.app.setup_wizard
and whosathere.app.faces_gui directly for their non-GUI helpers) never
touches a display.

Threading model: opening a webcam with the MSMF backend can block for
several seconds on Windows, so ALL camera work (open, read, reopen/backoff)
lives in a dedicated _CameraWorker thread. The Tk main thread only renders
the worker's latest frame every 50ms -- it never calls into cv2.VideoCapture,
which is what previously froze the window ("Not Responding") the moment the
enroll page appeared.
"""

import logging
import threading
import time
import tkinter as tk
from tkinter import ttk

from whosathere.app.setup_wizard import SHOTS, EnrollCollector, pose_for

log = logging.getLogger(__name__)

# No frame for this long -> show the error/help UI.
#
# This used to be 20.0, chosen against an estimate that a cold MSMF open takes
# "10-20s". Measured, MSMF actually takes ~23.3s on the dev machine -- i.e. the
# timeout was shorter than a *successful* open, so the scary "could not open
# the camera" help fired every single time before the preview appeared.
#
# Camera now prefers DSHOW (~0.3s to open), so the normal path shows the
# preview almost immediately. This stays generous for the MSMF fallback path:
# it must exceed a full slow open, or we're back to crying wolf.
CAMERA_ERROR_AFTER_S = 30.0
# Accept at most one enrollment sample per this interval. Long enough that
# the user can actually follow the per-shot pose instruction (fingerprint-
# enrollment style) before the next sample is taken.
SHOT_INTERVAL_S = 1.2
# Kept compact (rather than e.g. 360x270) so the preview + name row + progress
# label + start-scan button all comfortably fit above the wizard's fixed
# bottom nav bar even at the window's minimum size (560x560).
PREVIEW_SIZE = (320, 240)

CAMERA_ERROR_TEXT = (
    "Không mở được camera. Kiểm tra: (1) không app nào khác đang dùng camera, "
    "(2) Windows Settings > Privacy > Camera > cho phép desktop apps.\n"
    "Could not open the camera. Check: (1) no other app is using the camera, "
    "(2) Windows Settings > Privacy > Camera > allow desktop apps."
)


class _CameraWorker(threading.Thread):
    """Owns the Camera object entirely; the UI thread only reads
    `latest_frame`/`last_frame_at` (single reference/float assignments --
    safe under the GIL)."""

    def __init__(self):
        super().__init__(daemon=True, name="enroll-camera")
        self.latest_frame = None
        self.last_frame_at = 0.0
        self._stop_event = threading.Event()
        self._reset_event = threading.Event()

    def run(self):
        from whosathere.capture.camera import Camera

        camera = Camera()
        try:
            while not self._stop_event.is_set():
                if self._reset_event.is_set():
                    self._reset_event.clear()
                    camera.close()
                frame = camera.read()
                if frame is not None:
                    self.latest_frame = frame
                    self.last_frame_at = time.monotonic()
                    time.sleep(0.05)
                else:
                    # Camera.read() has its own reopen backoff; just idle a bit.
                    time.sleep(0.2)
        finally:
            camera.close()

    def stop(self):
        self._stop_event.set()

    def reset(self):
        """Force-close and reopen the camera on the worker thread."""
        self._reset_event.set()


class EnrollPanel(ttk.Frame):
    """Self-contained enroll UI: live preview, camera-error handling (with
    Retry + "open camera privacy settings" buttons), an optional name entry,
    and a start-scan/progress flow backed by EnrollCollector.

    Callers must call `enter()` when the panel becomes visible and `leave()`
    when it's hidden or the window is closing, to manage the camera + Tk
    `after()` polling lifecycle correctly (mirrors the wizard's original
    page-enter/page-leave hooks).
    """

    def __init__(
        self,
        parent,
        root: tk.Tk,
        store,
        *,
        fixed_name: str | None = None,
        shots: int = SHOTS,
        on_saved=None,  # callable(name: str, count: int) -> None, called once a scan finishes with count >= shots
    ):
        super().__init__(parent)
        self.root = root
        self._store = store
        self._shots = shots
        self._on_saved = on_saved

        self._pipeline = None
        self._pipeline_error: Exception | None = None
        self._pipeline_loading = False

        self._worker: _CameraWorker | None = None
        self._entered_at = 0.0
        self._camera_error_shown = False
        self._preview_photo = None
        self._last_rendered = None
        self._latest_frame = None
        self._collector = None
        self._scanning = False
        self._done = False
        self._preview_after_id = None
        self._active = False

        # Fixed-pixel holder around the preview label. ttk.Label's `width` is
        # measured in CHARACTERS, so sizing the label directly made the
        # reserved preview area depend on the font and the display DPI instead
        # of matching PREVIEW_SIZE -- and made the panel jump between the
        # "Opening camera..." text state and the image state.
        self._preview_holder = ttk.Frame(
            self, width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1]
        )
        self._preview_holder.pack(pady=4)
        self._preview_holder.pack_propagate(False)
        self._preview_label = ttk.Label(
            self._preview_holder,
            text="",
            anchor="center",
            background="#222222",
            wraplength=PREVIEW_SIZE[0],
        )
        self._preview_label.pack(fill="both", expand=True)

        self._camera_error_label = ttk.Label(self, text="", foreground="#c0392b", wraplength=380)
        self._camera_error_label.pack(anchor="w", fill="x")
        # Keep the wrap inside the panel: a fixed wraplength wider than the
        # host window (the faces manager is much narrower than the wizard)
        # clipped the error text off the right edge.
        self.bind("<Configure>", self._on_resize)

        self._error_buttons = ttk.Frame(self)
        self._retry_button = ttk.Button(
            self._error_buttons, text="Thử lại / Retry", command=self._retry_camera
        )
        self._privacy_button = ttk.Button(
            self._error_buttons,
            text="Mở cài đặt quyền Camera / Open camera privacy settings",
            command=self._open_privacy_settings,
        )

        if fixed_name is None:
            name_row = ttk.Frame(self)
            name_row.pack(anchor="w", fill="x", pady=4)
            ttk.Label(name_row, text="Tên / Name:").pack(side="left")
            self.name_var = tk.StringVar(value="owner")
            ttk.Entry(name_row, textvariable=self.name_var, width=24).pack(
                side="left", padx=(8, 0)
            )
        else:
            self.name_var = tk.StringVar(value=fixed_name)

        self._progress_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self._progress_var).pack(anchor="w", pady=4)

        self._start_button = ttk.Button(
            self, text="Đang tải model… / Loading model…", command=self._start_scan
        )
        self._start_button.pack(anchor="w", pady=4)
        self._start_button.state(["disabled"])

    def _on_resize(self, event):
        if event.width > 16:
            self._camera_error_label.configure(wraplength=event.width - 8)

    # ---------- lifecycle ----------

    def enter(self) -> None:
        """Call when the panel becomes visible: starts the camera worker and
        preview loop, and kicks off the (lazy, background) model load if it
        hasn't started yet. Never blocks the Tk thread."""
        self._active = True
        self._entered_at = time.monotonic()
        self._camera_error_shown = False
        self._camera_error_label.configure(text="")
        self._error_buttons.pack_forget()
        self._retry_button.pack_forget()
        self._privacy_button.pack_forget()
        self._preview_label.configure(
            text="Đang mở camera… / Opening camera…", image=""
        )
        if not self._pipeline_loading and self._pipeline is None and self._pipeline_error is None:
            self._pipeline_loading = True
            threading.Thread(target=self._load_pipeline, daemon=True).start()
        if self._worker is None or not self._worker.is_alive():
            self._worker = _CameraWorker()
            self._worker.start()
        if self._pipeline is not None and not self._scanning and not self._done:
            self._start_button.state(["!disabled"])
            self._start_button.configure(text="Bắt đầu quét / Start scan")
        self._tick_preview()

    def leave(self) -> None:
        """Call when the panel is hidden or the window is closing: stops the
        preview loop and the camera worker (which releases the camera)."""
        self._active = False
        self._scanning = False
        if self._preview_after_id is not None:
            try:
                self.root.after_cancel(self._preview_after_id)
            except Exception:
                pass
            self._preview_after_id = None
        if self._worker is not None:
            self._worker.stop()
            self._worker = None

    # ---------- model load ----------

    def _load_pipeline(self):
        try:
            from whosathere.vision.face import FacePipeline

            pipeline = FacePipeline()
        except Exception as e:  # noqa: BLE001 - report to UI, don't crash the thread
            self._pipeline_error = e
            log.exception("failed to load face model")
            return
        self._pipeline = pipeline
        try:
            self.root.after(0, self._on_pipeline_ready)
        except Exception:
            pass  # window may already be closed

    def _on_pipeline_ready(self):
        if self._pipeline is not None and not self._scanning and not self._done:
            self._start_button.state(["!disabled"])
            self._start_button.configure(text="Bắt đầu quét / Start scan")
        elif self._pipeline_error is not None:
            self._start_button.configure(text="Lỗi tải model / Model load failed")

    # ---------- camera preview ----------

    def _tick_preview(self):
        if not self._active or self._worker is None:
            return
        # Belt-and-suspenders for pipeline readiness: `_load_pipeline` (a
        # background thread) schedules `_on_pipeline_ready` via
        # `root.after(0, ...)`, but a Tk `after()` call made from a non-Tk
        # thread is not guaranteed to be serviced promptly. This tick runs
        # reliably on the Tk main thread every 50ms while the panel is
        # active; `_on_pipeline_ready` is idempotent.
        if self._pipeline is not None and not self._scanning and not self._done:
            self._on_pipeline_ready()
        frame = self._worker.latest_frame
        if frame is not None and frame is not self._last_rendered:
            self._last_rendered = frame
            self._latest_frame = frame
            if self._camera_error_shown:
                # camera came back (e.g. after the user fixed the privacy toggle)
                self._camera_error_shown = False
                self._camera_error_label.configure(text="")
                self._error_buttons.pack_forget()
            self._render_preview(frame)
        elif frame is None:
            waited = time.monotonic() - self._entered_at
            if waited > CAMERA_ERROR_AFTER_S and not self._camera_error_shown:
                self._show_camera_error()
        self._preview_after_id = self.root.after(50, self._tick_preview)

    def _render_preview(self, frame_bgr):
        import cv2
        from PIL import Image, ImageTk

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb).resize(PREVIEW_SIZE)
        photo = ImageTk.PhotoImage(img)
        self._preview_photo = photo  # keep a reference or Tk garbage-collects it
        self._preview_label.configure(image=photo, text="")

    def _show_camera_error(self):
        self._camera_error_shown = True
        self._preview_label.configure(text="", image="")
        self._camera_error_label.configure(text=CAMERA_ERROR_TEXT)
        self._error_buttons.pack(anchor="w", pady=4)
        # Stacked, not side-by-side: together these two are ~430px wide, which
        # overflowed the faces manager's narrower window and cut the privacy
        # button off the right edge. Vertical overflow is scrollable; horizontal
        # overflow is just lost.
        self._retry_button.pack(anchor="w")
        self._privacy_button.pack(anchor="w", pady=(4, 0))

    def _open_privacy_settings(self):
        from whosathere.capture.camera import open_camera_privacy_settings

        try:
            open_camera_privacy_settings()
        except Exception:
            log.exception("failed to open camera privacy settings")

    def _retry_camera(self):
        self._entered_at = time.monotonic()
        self._camera_error_shown = False
        self._camera_error_label.configure(text="")
        self._error_buttons.pack_forget()
        self._preview_label.configure(text="Đang mở camera… / Opening camera…", image="")
        if self._worker is not None and self._worker.is_alive():
            self._worker.reset()
        else:
            self._worker = _CameraWorker()
            self._worker.start()

    # ---------- scan ----------

    def _start_scan(self):
        if self._pipeline is None or self._scanning:
            return
        self._scanning = True
        self._collector = EnrollCollector(
            self._pipeline, shots=self._shots, min_interval_s=SHOT_INTERVAL_S
        )
        self._start_button.state(["disabled"])
        self._start_button.configure(text="Đang quét… / Scanning…")
        self._progress_var.set(f"Tấm 1/{self._shots}: {pose_for(0)}")
        threading.Thread(target=self._scan_loop, daemon=True).start()

    def _scan_loop(self):
        last_seen = None
        collector = self._collector
        prev_count = 0
        while self._scanning and not collector.done:
            frame = self._latest_frame
            if frame is not None and frame is not last_seen:
                last_seen = frame
                n = collector.feed(frame)
                if n != prev_count:
                    prev_count = n
                    self.root.after(0, lambda n=n: self._on_shot_captured(n))
            else:
                time.sleep(0.03)  # wait for a fresh frame without burning a core
        if not self._scanning:
            return  # cancelled (window closed / panel left mid-scan)
        name = self.name_var.get().strip() or "owner"
        try:
            n = collector.save(self._store, name)
        except Exception:
            log.exception("failed to save enrollment")
            n = 0
        self._scanning = False
        self.root.after(0, lambda: self._on_scan_done(name, n))

    def _on_shot_captured(self, n: int):
        """One sample just got accepted: beep, flash the preview border green,
        and show the pose instruction for the NEXT shot (fingerprint style)."""
        try:
            self.root.bell()
        except Exception:
            pass
        self._preview_label.configure(background="#2ecc71")
        self.root.after(
            180, lambda: self._preview_label.configure(background="#222222")
        )
        if n < self._shots:
            self._progress_var.set(f"Tấm {n + 1}/{self._shots}: {pose_for(n)}")
        else:
            self._progress_var.set(f"{n}/{self._shots} — đang lưu… / saving…")

    def _on_scan_done(self, name: str, n: int):
        if n >= self._shots:
            self._done = True
            store_path = getattr(self._store, "path", None)
            self._progress_var.set(
                f"{n}/{self._shots} — đã lưu / saved"
                + (f"\n{store_path}" if store_path else "")
            )
            self._start_button.configure(text="Đã hoàn tất / Done")
            from tkinter import messagebox

            messagebox.showinfo(
                "WhoSatHere",
                f"Đã lưu {n} mẫu khuôn mặt cho '{name}'.\n"
                "(Dữ liệu là vector đặc trưng, không phải ảnh — lưu tại "
                f"{store_path or 'thư mục dữ liệu của app'}.)\n\n"
                f"Saved {n} face samples for '{name}'.\n"
                "(Stored as embeddings, not photos.)",
                parent=self.root,
            )
            if self._on_saved:
                self._on_saved(name, n)
        else:
            self._progress_var.set(f"{n}/{self._shots} — chưa đủ, thử lại / not enough, retry")
            self._start_button.state(["!disabled"])
            self._start_button.configure(text="Bắt đầu quét / Start scan")

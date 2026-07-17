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
"""

import logging
import threading
import tkinter as tk
from tkinter import ttk

from whosathere.app.setup_wizard import SHOTS, EnrollCollector

log = logging.getLogger(__name__)

CAMERA_ERROR_ATTEMPTS = 60  # ~3s at 50ms tick before showing "camera unavailable"
PREVIEW_SIZE = (360, 270)

CAMERA_ERROR_TEXT = (
    "Không mở được camera. Kiểm tra: (1) không app nào khác đang dùng camera, "
    "(2) Windows Settings > Privacy > Camera > cho phép desktop apps.\n"
    "Could not open the camera. Check: (1) no other app is using the camera, "
    "(2) Windows Settings > Privacy > Camera > allow desktop apps."
)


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

        self._camera = None
        self._camera_attempts = 0
        self._camera_error_shown = False
        self._preview_photo = None
        self._latest_frame = None
        self._collector = None
        self._scanning = False
        self._done = False
        self._preview_after_id = None
        self._active = False

        self._preview_label = ttk.Label(self, text="", anchor="center", background="#222222")
        self._preview_label.pack(pady=4)
        self._preview_label.configure(width=45)

        self._camera_error_label = ttk.Label(self, text="", foreground="#c0392b", wraplength=500)
        self._camera_error_label.pack(anchor="w")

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

    # ---------- lifecycle ----------

    def enter(self) -> None:
        """Call when the panel becomes visible: opens the camera, starts the
        preview loop, and kicks off the (lazy, background) model load if it
        hasn't started yet."""
        self._active = True
        self._camera_attempts = 0
        self._camera_error_shown = False
        self._camera_error_label.configure(text="")
        self._error_buttons.pack_forget()
        self._retry_button.pack_forget()
        self._privacy_button.pack_forget()
        if not self._pipeline_loading and self._pipeline is None and self._pipeline_error is None:
            self._pipeline_loading = True
            threading.Thread(target=self._load_pipeline, daemon=True).start()
        if self._camera is None:
            from whosathere.capture.camera import Camera

            self._camera = Camera()
        if self._pipeline is not None and not self._scanning and not self._done:
            self._start_button.state(["!disabled"])
            self._start_button.configure(text="Bắt đầu quét / Start scan")
        self._tick_preview()

    def leave(self) -> None:
        """Call when the panel is hidden or the window is closing: stops the
        preview loop and releases the camera."""
        self._active = False
        self._scanning = False
        if self._preview_after_id is not None:
            try:
                self.root.after_cancel(self._preview_after_id)
            except Exception:
                pass
            self._preview_after_id = None
        if self._camera is not None:
            try:
                self._camera.close()
            except Exception:
                log.exception("failed to close camera")
            self._camera = None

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
        if not self._active or self._camera is None:
            return
        # Belt-and-suspenders for pipeline readiness: `_load_pipeline` (a
        # background thread) schedules `_on_pipeline_ready` via
        # `root.after(0, ...)` as soon as the model finishes loading, but a
        # Tk `after()` call made from a non-Tk thread is not guaranteed to be
        # serviced promptly (Tk is not thread-safe). This tick already runs
        # reliably on the Tk main thread every 50ms while the panel is
        # active, so use it to catch up if that cross-thread callback was
        # ever missed -- `_on_pipeline_ready` is idempotent, so calling it
        # repeatedly is harmless.
        if self._pipeline is not None and not self._scanning and not self._done:
            self._on_pipeline_ready()
        frame = self._camera.read()
        if frame is not None:
            self._camera_attempts = 0
            self._latest_frame = frame
            self._render_preview(frame)
        else:
            self._camera_attempts += 1
            if self._camera_attempts > CAMERA_ERROR_ATTEMPTS and not self._camera_error_shown:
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
        self._camera_error_label.configure(text=CAMERA_ERROR_TEXT)
        self._error_buttons.pack(anchor="w", pady=4)
        self._retry_button.pack(side="left")
        self._privacy_button.pack(side="left", padx=(8, 0))

    def _open_privacy_settings(self):
        from whosathere.capture.camera import open_camera_privacy_settings

        try:
            open_camera_privacy_settings()
        except Exception:
            log.exception("failed to open camera privacy settings")

    def _retry_camera(self):
        self._camera_attempts = 0
        self._camera_error_shown = False
        self._camera_error_label.configure(text="")
        self._error_buttons.pack_forget()
        if self._camera is not None:
            try:
                self._camera.close()
            except Exception:
                pass
        from whosathere.capture.camera import Camera

        self._camera = Camera()
        self._tick_preview()

    # ---------- scan ----------

    def _start_scan(self):
        if self._pipeline is None or self._scanning:
            return
        self._scanning = True
        self._collector = EnrollCollector(self._pipeline, shots=self._shots)
        self._start_button.state(["disabled"])
        self._start_button.configure(text="Đang quét… / Scanning…")
        self._progress_var.set(f"0/{self._shots}…")
        threading.Thread(target=self._scan_loop, daemon=True).start()

    def _scan_loop(self):
        last_seen = None
        collector = self._collector
        while self._scanning and not collector.done:
            frame = self._latest_frame
            if frame is not None and frame is not last_seen:
                last_seen = frame
                n = collector.feed(frame)
                self.root.after(0, lambda n=n: self._progress_var.set(f"{n}/{self._shots}…"))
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

    def _on_scan_done(self, name: str, n: int):
        if n >= self._shots:
            self._done = True
            self._progress_var.set(f"{n}/{self._shots} — đã lưu / saved")
            self._start_button.configure(text="Đã hoàn tất / Done")
            if self._on_saved:
                self._on_saved(name, n)
        else:
            self._progress_var.set(f"{n}/{self._shots} — chưa đủ, thử lại / not enough, retry")
            self._start_button.state(["!disabled"])
            self._start_button.configure(text="Bắt đầu quét / Start scan")

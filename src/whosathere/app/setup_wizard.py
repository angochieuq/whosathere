"""First-run GUI setup wizard: enroll a face, optionally wire up Telegram.

Design note: the two pieces of *logic* that matter for correctness --
collecting enrollment samples and persisting Telegram settings -- are kept
as plain classes/functions with no tkinter dependency, so they can be unit
tested with the same FakeCamera/FakePipeline style fakes used elsewhere
(see tests/test_enroll.py). tkinter (and PIL/cv2 for the live preview) are
only imported inside run_setup_wizard(), which is never called from tests,
so headless CI never touches a display.
"""

from whosathere.notify.base import Alert
from whosathere.notify.telegram import TelegramNotifier, set_telegram_token

SHOTS = 8


class EnrollCollector:
    """Accumulates single-face embeddings from fed frames until `shots` collected.

    feed() is cheap to call from a live camera loop (GUI or otherwise): it
    runs the pipeline on one frame, keeps the embedding only if exactly one
    face was found, and reports the running count so callers can render
    progress (e.g. "3/8...").
    """

    def __init__(self, pipeline, shots: int = SHOTS):
        self._pipeline = pipeline
        self.shots = shots
        self._samples: list = []

    @property
    def done(self) -> bool:
        return len(self._samples) >= self.shots

    @property
    def count(self) -> int:
        return len(self._samples)

    def feed(self, frame) -> int:
        """Run detection on `frame`; keep it if it has exactly one face. Returns count so far."""
        if frame is None or self.done:
            return len(self._samples)
        embeddings = self._pipeline.embeddings(frame)
        if len(embeddings) == 1:
            self._samples.append(embeddings[0])
        return len(self._samples)

    def save(self, store, name: str) -> int:
        """Persist collected samples under `name`. No-op (returns 0) if none collected."""
        if self._samples:
            store.save(name, list(self._samples))
        return len(self._samples)


def save_telegram_settings(token: str, chat_id: str, config_path=None) -> None:
    """Store the bot token in the OS credential manager and persist chat_id +
    telegram.enabled=True in config.yaml. Extracted from the wizard so it can
    be unit tested without tkinter.
    """
    from whosathere.config import load_config, save_config

    set_telegram_token(token)
    cfg = load_config(config_path)
    cfg.telegram.enabled = True
    cfg.telegram.chat_id = chat_id
    save_config(cfg, config_path)


def send_test_telegram(token: str, chat_id: str) -> tuple[bool, str]:
    """Send a test alert. Returns (ok, message) -- message is always safe to
    display (never contains the raw exception, which could leak the token).
    """
    try:
        TelegramNotifier(chat_id, token).send(Alert("WhoSatHere", "Test OK ✅", None))
        return True, "✔ Gửi thành công / Sent OK"
    except Exception:
        return False, "✖ Không gửi được — kiểm tra token/chat id / Send failed — check token/chat id"


def run_setup_wizard() -> bool:
    """Show the first-run wizard. Returns True if the user finished it
    (Finish & run), False if the window was closed early.
    """
    import logging
    import threading
    import tkinter as tk
    from tkinter import ttk

    from whosathere.config import app_data_dir

    log = logging.getLogger(__name__)

    class _WizardApp:
        def __init__(self, root: tk.Tk):
            self.root = root
            self.finished = False

            self._page = 1
            self._pages: dict[int, ttk.Frame] = {}

            # page 2 (enroll) state -- lives in the shared EnrollPanel widget,
            # built in _build_page2()
            self._enroll_panel = None

            # page 3 (telegram) state -- nothing persistent needed

            root.title("WhoSatHere — Thiết lập lần đầu / First-time setup")
            root.geometry("560x460")
            root.minsize(560, 460)
            root.protocol("WM_DELETE_WINDOW", self._on_close)

            self._container = ttk.Frame(root)
            self._container.pack(fill="both", expand=True)

            self._build_page1()
            self._build_page2()
            self._build_page3()
            self._build_page4()
            self._show_page(1)

        # ---------- helpers ----------

        def _bi(self, parent, vi: str, en: str, bold: bool = False, wraplength: int = 500):
            frame = ttk.Frame(parent)
            font_vi = ("Segoe UI", 11, "bold" if bold else "normal")
            ttk.Label(frame, text=vi, font=font_vi, wraplength=wraplength, justify="left").pack(
                anchor="w"
            )
            ttk.Label(
                frame,
                text=en,
                font=("Segoe UI", 8),
                foreground="#888888",
                wraplength=wraplength,
                justify="left",
            ).pack(anchor="w")
            return frame

        def _show_page(self, n: int):
            if self._page == 2 and n != 2:
                self._enroll_panel.leave()
            for i, frame in self._pages.items():
                frame.pack_forget()
            self._page = n
            self._pages[n].pack(fill="both", expand=True, padx=16, pady=16)
            if n == 2:
                self._enroll_panel.enter()

        # ---------- page 1: welcome ----------

        def _build_page1(self):
            f = ttk.Frame(self._container)
            self._pages[1] = f

            self._bi(
                f,
                "Chào mừng đến với WhoSatHere",
                "Welcome to WhoSatHere",
                bold=True,
            ).pack(anchor="w", pady=(0, 12))

            bullets = [
                (
                    "• Canh máy khi bạn khóa màn hình.",
                    "Watches the webcam while your screen is locked.",
                ),
                (
                    "• Nhận diện chủ máy — im lặng khi đúng là bạn.",
                    "Recognizes the owner — stays silent when it's you.",
                ),
                (
                    "• Chụp ảnh + báo Telegram khi có người lạ.",
                    "Captures a photo + sends a Telegram alert for strangers.",
                ),
            ]
            for vi, en in bullets:
                self._bi(f, vi, en).pack(anchor="w", pady=4)

            self._bi(
                f,
                "Đèn LED webcam luôn sáng khi đang hoạt động — minh bạch, không phải spyware.",
                "The webcam LED stays lit while active — transparent, not spyware.",
            ).pack(anchor="w", pady=(16, 0))

            nav = ttk.Frame(f)
            nav.pack(side="bottom", fill="x", pady=(20, 0))
            ttk.Button(nav, text="Tiếp / Next", command=lambda: self._show_page(2)).pack(
                side="right"
            )

        # ---------- page 2: enroll ----------

        def _build_page2(self):
            from whosathere.app.enroll_panel import EnrollPanel
            from whosathere.enroll.store import OwnerStore

            f = ttk.Frame(self._container)
            self._pages[2] = f

            self._bi(
                f,
                "Đăng ký khuôn mặt",
                "Enroll your face",
                bold=True,
            ).pack(anchor="w", pady=(0, 8))

            store = OwnerStore(app_data_dir() / "owners.npz")
            self._enroll_panel = EnrollPanel(f, self.root, store, on_saved=self._on_enroll_saved)
            self._enroll_panel.pack(fill="both", expand=False)

            self._bi(
                f,
                "Nhìn thẳng camera, xoay nhẹ đầu sang trái/phải.",
                "Look straight at the camera, gently turn your head left/right.",
            ).pack(anchor="w", pady=(8, 4))

            nav = ttk.Frame(f)
            nav.pack(side="bottom", fill="x", pady=(12, 0))
            ttk.Button(nav, text="Quay lại / Back", command=lambda: self._show_page(1)).pack(
                side="left"
            )
            self._next2_button = ttk.Button(
                nav, text="Tiếp / Next", command=lambda: self._show_page(3)
            )
            self._next2_button.pack(side="right")
            self._next2_button.state(["disabled"])

        def _on_enroll_saved(self, name: str, n: int):
            self._next2_button.state(["!disabled"])

        # ---------- page 3: telegram ----------

        def _build_page3(self):
            f = ttk.Frame(self._container)
            self._pages[3] = f

            self._bi(
                f,
                "Cảnh báo Telegram (tuỳ chọn)",
                "Telegram alerts (optional)",
                bold=True,
            ).pack(anchor="w", pady=(0, 8))

            howto = [
                ("1. Mở Telegram, chat với @BotFather.", "Open Telegram, chat with @BotFather."),
                (
                    "2. Gõ /newbot, làm theo hướng dẫn, dán token vào ô bên dưới.",
                    "Send /newbot, follow the steps, paste the token below.",
                ),
                (
                    "3. Chat với @userinfobot để lấy Chat ID của bạn.",
                    "Chat with @userinfobot to get your Chat ID.",
                ),
            ]
            for vi, en in howto:
                self._bi(f, vi, en).pack(anchor="w", pady=2)

            token_row = ttk.Frame(f)
            token_row.pack(anchor="w", fill="x", pady=(12, 4))
            ttk.Label(token_row, text="Bot token:").pack(side="left")
            self._token_var = tk.StringVar()
            ttk.Entry(token_row, textvariable=self._token_var, show="*", width=36).pack(
                side="left", padx=(8, 0)
            )

            chat_row = ttk.Frame(f)
            chat_row.pack(anchor="w", fill="x", pady=4)
            ttk.Label(chat_row, text="Chat ID:").pack(side="left")
            self._chat_id_var = tk.StringVar()
            ttk.Entry(chat_row, textvariable=self._chat_id_var, width=24).pack(
                side="left", padx=(8, 0)
            )

            self._telegram_result_var = tk.StringVar(value="")
            ttk.Label(f, textvariable=self._telegram_result_var, wraplength=500).pack(
                anchor="w", pady=4
            )

            btn_row = ttk.Frame(f)
            btn_row.pack(anchor="w", pady=8)
            ttk.Button(btn_row, text="Gửi thử / Send test", command=self._send_test).pack(
                side="left"
            )
            ttk.Button(btn_row, text="Lưu / Save", command=self._save_telegram).pack(
                side="left", padx=(8, 0)
            )

            nav = ttk.Frame(f)
            nav.pack(side="bottom", fill="x", pady=(12, 0))
            ttk.Button(nav, text="Quay lại / Back", command=lambda: self._show_page(2)).pack(
                side="left"
            )
            ttk.Button(
                nav, text="Bỏ qua / Skip", command=lambda: self._show_page(4)
            ).pack(side="right")

        def _send_test(self):
            token = self._token_var.get().strip()
            chat_id = self._chat_id_var.get().strip()
            if not token or not chat_id:
                self._telegram_result_var.set("Nhập token và chat id trước / Enter token and chat id first")
                return
            self._telegram_result_var.set("Đang gửi… / Sending…")

            def worker():
                ok, msg = send_test_telegram(token, chat_id)
                self.root.after(0, lambda: self._telegram_result_var.set(msg))

            threading.Thread(target=worker, daemon=True).start()

        def _save_telegram(self):
            token = self._token_var.get().strip()
            chat_id = self._chat_id_var.get().strip()
            if not token or not chat_id:
                self._telegram_result_var.set("Nhập token và chat id trước / Enter token and chat id first")
                return
            try:
                save_telegram_settings(token, chat_id)
            except Exception:
                log.exception("failed to save telegram settings")
                self._telegram_result_var.set(
                    "Không lưu được — thử lại / Failed to save — try again"
                )
                return
            self._show_page(4)

        # ---------- page 4: done ----------

        def _build_page4(self):
            f = ttk.Frame(self._container)
            self._pages[4] = f

            self._bi(f, "Hoàn tất!", "All set!", bold=True).pack(anchor="w", pady=(0, 12))

            rows = [
                ("Xanh = đang nghỉ (disarmed).", "Green = idle (disarmed)."),
                ("Đỏ = đang canh (armed).", "Red = watching (armed)."),
                ("Vàng = mất camera.", "Yellow = camera unavailable."),
                (
                    "Nhấn Win+L để khóa máy — WhoSatHere tự động bật canh.",
                    "Press Win+L to lock — WhoSatHere arms automatically.",
                ),
                (
                    "Chuột phải vào icon khay để xem menu (Arm now, Disarm, Open incidents, Quit).",
                    "Right-click the tray icon for the menu.",
                ),
            ]
            for vi, en in rows:
                self._bi(f, "• " + vi, en).pack(anchor="w", pady=3)

            self._autostart_var = tk.BooleanVar(value=False)
            ttk.Checkbutton(
                f,
                text="Khởi động cùng Windows / Start with Windows",
                variable=self._autostart_var,
            ).pack(anchor="w", pady=(16, 0))

            nav = ttk.Frame(f)
            nav.pack(side="bottom", fill="x", pady=(20, 0))
            ttk.Button(nav, text="Quay lại / Back", command=lambda: self._show_page(3)).pack(
                side="left"
            )
            ttk.Button(
                nav, text="Hoàn tất & chạy / Finish & run", command=self._finish
            ).pack(side="right")

        def _finish(self):
            if self._autostart_var.get():
                try:
                    from whosathere.app.autostart import enable_autostart

                    enable_autostart()
                except Exception:
                    log.exception("failed to enable autostart")
            self.finished = True
            self._enroll_panel.leave()
            self.root.destroy()

        def _on_close(self):
            self._enroll_panel.leave()
            self.root.destroy()

    root = tk.Tk()
    app = _WizardApp(root)
    try:
        root.mainloop()
    finally:
        app._enroll_panel.leave()
    return app.finished

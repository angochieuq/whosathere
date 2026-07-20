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
from whosathere.notify.email import EmailNotifier, set_email_password, smtp_preset_for
from whosathere.notify.telegram import TelegramNotifier, set_telegram_token
from whosathere.notify.zalo import ZaloNotifier, set_zalo_token

SHOTS = 8

# Fingerprint-style guided enrollment: one instruction per shot, so the 8
# samples cover genuinely different poses instead of 8 copies of one face.
POSES = [
    "Nhìn thẳng vào camera / Look straight at the camera",
    "Xoay mặt sang TRÁI một chút / Turn your face slightly LEFT",
    "Xoay mặt sang PHẢI một chút / Turn your face slightly RIGHT",
    "Ngẩng đầu lên nhẹ / Tilt your head UP slightly",
    "Cúi đầu xuống nhẹ / Tilt your head DOWN slightly",
    "Ngồi GẦN màn hình hơn / Move a bit CLOSER",
    "Ngồi LÙI ra xa hơn / Sit back a bit FARTHER",
    "Nhìn thẳng lần cuối / Look straight one last time",
]


def pose_for(shot_index: int) -> str:
    """Instruction for the shot about to be captured (clamped to the last)."""
    return POSES[min(shot_index, len(POSES) - 1)]


def _open_url(url: str) -> None:
    """Open `url` in the user's default browser. Never raises -- a failed
    browser launch shouldn't crash the wizard, just gets logged."""
    import logging
    import webbrowser

    try:
        webbrowser.open(url)
    except Exception:
        logging.getLogger(__name__).exception("failed to open url %r", url)


def _link_button(parent, text: str, url: str):
    """A clickable, underlined blue label that opens `url` on click -- a
    lightweight stand-in for a hyperlink since ttk has no native link widget.
    tkinter is imported lazily here (not at module scope) so importing this
    module stays headless-safe; see the module docstring."""
    import tkinter as tk

    label = tk.Label(
        parent,
        text=text,
        fg="#2563eb",
        font=("Segoe UI", 9, "underline"),
        cursor="hand2",
    )
    label.bind("<Button-1>", lambda _e: _open_url(url))
    return label


class EnrollCollector:
    """Accumulates single-face embeddings from fed frames until `shots` collected.

    feed() is cheap to call from a live camera loop (GUI or otherwise): it
    runs the pipeline on one frame, keeps the embedding only if exactly one
    face was found, and reports the running count so callers can render
    progress (e.g. "3/8...").
    """

    def __init__(self, pipeline, shots: int = SHOTS, min_interval_s: float = 0.0, clock=None):
        import time

        self._pipeline = pipeline
        self.shots = shots
        self._samples: list = []
        # Pacing: accept at most one sample per min_interval_s, so a webcam
        # burst (~30 near-identical frames/s) can't fill all 8 shots in under
        # a second. Spread-out samples give the matcher pose variety.
        self._min_interval_s = min_interval_s
        self._clock = clock if clock is not None else time.monotonic
        self._last_accept: float | None = None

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
        now = self._clock()
        if (
            self._last_accept is not None
            and self._min_interval_s > 0
            and now - self._last_accept < self._min_interval_s
        ):
            return len(self._samples)
        embeddings = self._pipeline.embeddings(frame)
        if len(embeddings) == 1:
            self._samples.append(embeddings[0])
            self._last_accept = now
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


def save_zalo_settings(token: str, chat_id: str, config_path=None) -> None:
    """Store the Zalo bot token in the OS credential manager and persist
    chat_id + zalo.enabled=True in config.yaml. Extracted from the wizard so
    it can be unit tested without tkinter.
    """
    from whosathere.config import load_config, save_config

    set_zalo_token(token)
    cfg = load_config(config_path)
    cfg.zalo.enabled = True
    cfg.zalo.chat_id = chat_id
    save_config(cfg, config_path)


def send_test_zalo(token: str, chat_id: str) -> tuple[bool, str]:
    """Send a test alert. Returns (ok, message) -- message is always safe to
    display (never contains the raw exception, which could leak the token).
    """
    try:
        ZaloNotifier(chat_id, token).send(Alert("WhoSatHere", "Test OK ✅", None))
        return True, "✔ Gửi thành công / Sent OK"
    except Exception:
        return False, "✖ Không gửi được — kiểm tra token/chat id / Send failed — check token/chat id"


def save_email_settings(
    smtp_host: str,
    port: int,
    username: str,
    password: str,
    to: str,
    use_tls: bool,
    config_path=None,
) -> None:
    """Store the SMTP password in the OS credential manager and persist the
    rest of the email settings + email.enabled=True in config.yaml. Extracted
    from the wizard so it can be unit tested without tkinter.
    """
    from whosathere.config import load_config, save_config

    set_email_password(password)
    cfg = load_config(config_path)
    cfg.email.enabled = True
    cfg.email.smtp_host = smtp_host
    cfg.email.smtp_port = port
    cfg.email.username = username
    cfg.email.to = to
    cfg.email.use_tls = use_tls
    save_config(cfg, config_path)


def resolve_email_settings(
    email: str, password: str, advanced: dict | None = None
) -> dict | None:
    """Turn the wizard's minimal "email + password" input into kwargs for
    save_email_settings()/send_test_email(), auto-detecting the SMTP host
    from the address domain when possible.

    - If `smtp_preset_for(email)` matches a known provider, the host/port/
      use_tls are taken from the preset; `username` and `to` are both the
      given email (send alerts to yourself).
    - If no preset matches, `advanced` (a dict with "smtp_host", "port",
      "use_tls" keys, as filled in by the wizard's Advanced/Nâng cao
      section) is used instead. `port` must already be an int.
    - Returns None if email/password are missing, or if there's no preset
      and no usable `advanced` dict -- callers should prompt the user to
      fill in the Advanced section in that case.
    """
    email = (email or "").strip()
    password = password or ""
    if not email or not password:
        return None

    preset = smtp_preset_for(email)
    if preset is not None:
        host, port, use_tls = preset
    elif advanced:
        host = (advanced.get("smtp_host") or "").strip()
        port = advanced.get("port")
        use_tls = advanced.get("use_tls", True)
        if not host or not port:
            return None
    else:
        return None

    return {
        "smtp_host": host,
        "port": port,
        "username": email,
        "password": password,
        "to": email,
        "use_tls": use_tls,
    }


def send_test_email(cfg: "EmailConfig", password: str | None) -> None:
    """Send a test alert over the given (not-yet-saved) email config. Raises
    on failure -- the exception text may contain internal detail (though
    never the password, which EmailNotifier redacts), so GUI callers must
    catch it and show a generic message, never the raw exception text.
    """
    EmailNotifier(cfg, password).send(Alert("WhoSatHere", "Test OK ✅", None))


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

    class _ScrollFrame(ttk.Frame):
        """Vertically scrollable container: a Canvas + inner Frame (`.body`)
        + a Scrollbar that only shows up when the content doesn't fit.

        Callers pack/grid their content into `.body`, not into this frame
        directly. Used to wrap each wizard page's content area so tall
        content (long tab contents, the enroll preview + progress + button)
        stays reachable even when the window is small -- the mouse wheel
        scrolls while the pointer is over the page, and the fixed bottom nav
        bar (Back/Next/Finish, Save/Send-test) lives outside this frame so
        it's never pushed off-screen or clipped.
        """

        def __init__(self, parent):
            super().__init__(parent)
            self._canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
            self._vsb = ttk.Scrollbar(self, orient="vertical", command=self._canvas.yview)
            self.body = ttk.Frame(self._canvas)

            self._canvas.configure(yscrollcommand=self._vsb.set)
            self._canvas.pack(side="left", fill="both", expand=True)
            # the scrollbar itself is packed/unpacked lazily in
            # _update_scrollbar() -- only shown when content overflows.

            self._window = self._canvas.create_window((0, 0), window=self.body, anchor="nw")

            self.body.bind("<Configure>", self._on_body_configure)
            self._canvas.bind("<Configure>", self._on_canvas_configure)
            self._canvas.bind("<Enter>", self._bind_wheel)
            self._canvas.bind("<Leave>", self._unbind_wheel)

        def _on_body_configure(self, _event=None):
            self._canvas.configure(scrollregion=self._canvas.bbox("all"))
            self._update_scrollbar()

        def _on_canvas_configure(self, event):
            self._canvas.itemconfigure(self._window, width=event.width)
            self._update_scrollbar()

        def _update_scrollbar(self):
            bbox = self._canvas.bbox("all")
            needed = (bbox[3] - bbox[1]) if bbox else 0
            visible = self._canvas.winfo_height()
            if needed > visible:
                if not self._vsb.winfo_ismapped():
                    self._vsb.pack(side="right", fill="y")
            else:
                if self._vsb.winfo_ismapped():
                    self._vsb.pack_forget()

        def _bind_wheel(self, _event=None):
            self._canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        def _unbind_wheel(self, _event=None):
            self._canvas.unbind_all("<MouseWheel>")

        def _on_mousewheel(self, event):
            self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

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
            root.geometry("620x640")
            root.minsize(560, 560)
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

            # Nav bar packed FIRST so it always reserves its height at the
            # bottom of the page, regardless of how tall the scrollable
            # content above ends up being -- this is what stops it from
            # being clipped on a small/short window.
            nav = ttk.Frame(f)
            nav.pack(side="bottom", fill="x", pady=(8, 0))
            ttk.Button(nav, text="Tiếp / Next", command=lambda: self._show_page(2)).pack(
                side="right"
            )

            scroll = _ScrollFrame(f)
            scroll.pack(fill="both", expand=True)
            c = scroll.body

            self._bi(
                c,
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
                self._bi(c, vi, en).pack(anchor="w", pady=4)

            self._bi(
                c,
                "Đèn LED webcam luôn sáng khi đang hoạt động — minh bạch, không phải spyware.",
                "The webcam LED stays lit while active — transparent, not spyware.",
            ).pack(anchor="w", pady=(16, 0))

        # ---------- page 2: enroll ----------

        def _build_page2(self):
            from whosathere.app.enroll_panel import EnrollPanel
            from whosathere.enroll.store import OwnerStore

            f = ttk.Frame(self._container)
            self._pages[2] = f

            nav = ttk.Frame(f)
            nav.pack(side="bottom", fill="x", pady=(8, 0))
            ttk.Button(nav, text="Quay lại / Back", command=lambda: self._show_page(1)).pack(
                side="left"
            )
            self._next2_button = ttk.Button(
                nav, text="Tiếp / Next", command=lambda: self._show_page(3)
            )
            self._next2_button.pack(side="right")
            self._next2_button.state(["disabled"])

            scroll = _ScrollFrame(f)
            scroll.pack(fill="both", expand=True)
            c = scroll.body

            self._bi(
                c,
                "Đăng ký khuôn mặt",
                "Enroll your face",
                bold=True,
            ).pack(anchor="w", pady=(0, 8))

            store = OwnerStore(app_data_dir() / "owners.npz")
            self._enroll_panel = EnrollPanel(c, self.root, store, on_saved=self._on_enroll_saved)
            self._enroll_panel.pack(fill="both", expand=False)

            self._bi(
                c,
                "Nhìn thẳng camera, xoay nhẹ đầu sang trái/phải.",
                "Look straight at the camera, gently turn your head left/right.",
            ).pack(anchor="w", pady=(8, 4))

        def _on_enroll_saved(self, name: str, n: int):
            self._next2_button.state(["!disabled"])

        # ---------- page 3: alerts (telegram + email) ----------

        def _build_page3(self):
            f = ttk.Frame(self._container)
            self._pages[3] = f

            nav = ttk.Frame(f)
            nav.pack(side="bottom", fill="x", pady=(8, 0))
            ttk.Button(nav, text="Quay lại / Back", command=lambda: self._show_page(2)).pack(
                side="left"
            )
            ttk.Button(
                nav, text="Bỏ qua / Skip", command=lambda: self._show_page(4)
            ).pack(side="right")

            scroll = _ScrollFrame(f)
            scroll.pack(fill="both", expand=True)
            c = scroll.body

            self._bi(
                c,
                "Cảnh báo (tuỳ chọn)",
                "Alerts (optional)",
                bold=True,
            ).pack(anchor="w", pady=(0, 8))

            # The notebook itself is not scrollable -- it's just sized to its
            # tallest tab's natural content height. It lives inside the page's
            # _ScrollFrame, so if a tab's content (links + fields + Save/Send
            # test buttons) is taller than the visible window, the whole page
            # scrolls and the buttons stay reachable instead of being clipped.
            notebook = ttk.Notebook(c)
            notebook.pack(fill="both", expand=True, pady=(0, 8))

            telegram_tab = ttk.Frame(notebook)
            zalo_tab = ttk.Frame(notebook)
            email_tab = ttk.Frame(notebook)
            notebook.add(telegram_tab, text="Telegram")
            notebook.add(zalo_tab, text="Zalo")
            notebook.add(email_tab, text="Email")

            self._build_telegram_tab(telegram_tab)
            self._build_zalo_tab(zalo_tab)
            self._build_email_tab(email_tab)

        def _build_telegram_tab(self, f):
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
                self._bi(f, vi, en, wraplength=480).pack(anchor="w", pady=2)

            link_row = ttk.Frame(f)
            link_row.pack(anchor="w", pady=(4, 4))
            _link_button(link_row, "Mở BotFather / Open BotFather", "https://t.me/BotFather").pack(
                side="left"
            )
            _link_button(
                link_row, "Lấy chat id (@userinfobot) / Get chat id", "https://t.me/userinfobot"
            ).pack(side="left", padx=(16, 0))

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
            ttk.Label(f, textvariable=self._telegram_result_var, wraplength=480).pack(
                anchor="w", pady=4
            )

            btn_row = ttk.Frame(f)
            btn_row.pack(anchor="w", pady=8)
            ttk.Button(btn_row, text="Gửi thử / Send test", command=self._send_test_telegram).pack(
                side="left"
            )
            ttk.Button(btn_row, text="Lưu / Save", command=self._save_telegram).pack(
                side="left", padx=(8, 0)
            )

        def _build_zalo_tab(self, f):
            howto = [
                (
                    "1. Mở bot.zaloplatforms.com trên máy tính, dùng Zalo trên điện thoại quét mã QR để đăng nhập.",
                    "Open bot.zaloplatforms.com on your computer, scan the QR code with Zalo on your phone to sign in.",
                ),
                (
                    "2. Tạo bot mới, đặt tên — Zalo sẽ nhắn cho bạn token của bot (dạng số:chuỗi bí mật).",
                    "Create a new bot, name it — Zalo will message you the bot token (format id:secret).",
                ),
                (
                    "3. Mở Zalo, chat (nhắn bất kỳ tin gì) với bot vừa tạo để nó biết chat id của bạn.",
                    "Open Zalo, send the bot any message so it learns your chat id.",
                ),
                (
                    "4. Dán token vào ô bên dưới rồi bấm Gửi thử — nếu thành công, chat id sẽ hiện trong "
                    "phản hồi getUpdates của bot (xem tài liệu bot.zaloplatforms.com) hoặc dán vào ô Chat ID.",
                    "Paste the token below then Send test — the chat id shows up in the bot's getUpdates "
                    "response (see bot.zaloplatforms.com docs) once you've messaged the bot; paste it into "
                    "the Chat ID field.",
                ),
            ]
            for vi, en in howto:
                self._bi(f, vi, en, wraplength=480).pack(anchor="w", pady=2)

            _link_button(
                f, "Mở trang tạo bot Zalo / Open Zalo bot console", "https://bot.zaloplatforms.com"
            ).pack(anchor="w", pady=(4, 4))

            token_row = ttk.Frame(f)
            token_row.pack(anchor="w", fill="x", pady=(12, 4))
            ttk.Label(token_row, text="Bot token:").pack(side="left")
            self._zalo_token_var = tk.StringVar()
            ttk.Entry(token_row, textvariable=self._zalo_token_var, show="*", width=36).pack(
                side="left", padx=(8, 0)
            )

            chat_row = ttk.Frame(f)
            chat_row.pack(anchor="w", fill="x", pady=4)
            ttk.Label(chat_row, text="Chat ID:").pack(side="left")
            self._zalo_chat_id_var = tk.StringVar()
            ttk.Entry(chat_row, textvariable=self._zalo_chat_id_var, width=24).pack(
                side="left", padx=(8, 0)
            )

            self._zalo_result_var = tk.StringVar(value="")
            ttk.Label(f, textvariable=self._zalo_result_var, wraplength=480).pack(
                anchor="w", pady=4
            )

            btn_row = ttk.Frame(f)
            btn_row.pack(anchor="w", pady=8)
            ttk.Button(btn_row, text="Gửi thử / Send test", command=self._send_test_zalo).pack(
                side="left"
            )
            ttk.Button(btn_row, text="Lưu / Save", command=self._save_zalo).pack(
                side="left", padx=(8, 0)
            )

        def _build_email_tab(self, f):
            self._bi(
                f,
                "Chỉ cần nhập email + mật khẩu ứng dụng — WhoSatHere tự nhận "
                "cấu hình SMTP cho Gmail/Outlook/Yahoo/iCloud. Gmail/Yahoo/"
                "iCloud yêu cầu Mật khẩu ứng dụng (App Password), không phải "
                "mật khẩu thường.",
                "Just enter your email + app password — WhoSatHere auto-detects "
                "SMTP settings for Gmail/Outlook/Yahoo/iCloud. Gmail/Yahoo/"
                "iCloud require an App Password, not your regular password.",
                wraplength=480,
            ).pack(anchor="w", pady=(4, 4))

            _link_button(
                f,
                "Tạo App Password cho Gmail / Create Gmail App Password",
                "https://myaccount.google.com/apppasswords",
            ).pack(anchor="w", pady=(0, 8))

            email_row = ttk.Frame(f)
            email_row.pack(anchor="w", fill="x", pady=4)
            ttk.Label(email_row, text="Email của bạn / Your email:").pack(side="left")
            self._email_var = tk.StringVar()
            ttk.Entry(email_row, textvariable=self._email_var, width=30).pack(
                side="left", padx=(8, 0)
            )

            pw_row = ttk.Frame(f)
            pw_row.pack(anchor="w", fill="x", pady=4)
            ttk.Label(pw_row, text="Mật khẩu ứng dụng / App password:").pack(side="left")
            self._email_password_var = tk.StringVar()
            ttk.Entry(pw_row, textvariable=self._email_password_var, show="*", width=26).pack(
                side="left", padx=(8, 0)
            )

            self._email_autodetect_var = tk.StringVar(value="")
            ttk.Label(
                f,
                textvariable=self._email_autodetect_var,
                foreground="#15803d",
                wraplength=480,
            ).pack(anchor="w", pady=(2, 4))

            self._email_advanced_visible = False
            self._email_advanced_frame = ttk.Frame(f)

            host_row = ttk.Frame(self._email_advanced_frame)
            host_row.pack(anchor="w", fill="x", pady=4)
            ttk.Label(host_row, text="SMTP host:").pack(side="left")
            self._smtp_host_var = tk.StringVar()
            ttk.Entry(host_row, textvariable=self._smtp_host_var, width=26).pack(
                side="left", padx=(8, 0)
            )
            ttk.Label(host_row, text="Port:").pack(side="left", padx=(12, 0))
            self._smtp_port_var = tk.StringVar(value="587")
            ttk.Entry(host_row, textvariable=self._smtp_port_var, width=6).pack(
                side="left", padx=(8, 0)
            )

            self._email_use_tls_var = tk.BooleanVar(value=True)
            ttk.Checkbutton(
                self._email_advanced_frame,
                text="Dùng TLS (STARTTLS) / Use TLS (STARTTLS)",
                variable=self._email_use_tls_var,
            ).pack(anchor="w", pady=(4, 4))

            self._email_advanced_toggle = ttk.Button(
                f, text="▸ Nâng cao / Advanced", command=self._toggle_email_advanced
            )
            self._email_advanced_toggle.pack(anchor="w", pady=(0, 4))

            self._email_var.trace_add("write", self._on_email_changed)

            self._email_result_var = tk.StringVar(value="")
            ttk.Label(f, textvariable=self._email_result_var, wraplength=480).pack(
                anchor="w", pady=4
            )

            btn_row = ttk.Frame(f)
            btn_row.pack(anchor="w", pady=8)
            ttk.Button(btn_row, text="Gửi thử / Send test", command=self._send_test_email).pack(
                side="left"
            )
            ttk.Button(btn_row, text="Lưu / Save", command=self._save_email).pack(
                side="left", padx=(8, 0)
            )

        def _send_test_telegram(self):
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

        def _send_test_zalo(self):
            token = self._zalo_token_var.get().strip()
            chat_id = self._zalo_chat_id_var.get().strip()
            if not token or not chat_id:
                self._zalo_result_var.set("Nhập token và chat id trước / Enter token and chat id first")
                return
            self._zalo_result_var.set("Đang gửi… / Sending…")

            def worker():
                ok, msg = send_test_zalo(token, chat_id)
                self.root.after(0, lambda: self._zalo_result_var.set(msg))

            threading.Thread(target=worker, daemon=True).start()

        def _save_zalo(self):
            token = self._zalo_token_var.get().strip()
            chat_id = self._zalo_chat_id_var.get().strip()
            if not token or not chat_id:
                self._zalo_result_var.set("Nhập token và chat id trước / Enter token and chat id first")
                return
            try:
                save_zalo_settings(token, chat_id)
            except Exception:
                log.exception("failed to save zalo settings")
                self._zalo_result_var.set(
                    "Không lưu được — thử lại / Failed to save — try again"
                )
                return
            self._show_page(4)

        def _set_email_advanced_visible(self, visible: bool):
            if visible == self._email_advanced_visible:
                return
            self._email_advanced_visible = visible
            if visible:
                self._email_advanced_frame.pack(anchor="w", fill="x", pady=(0, 4))
                self._email_advanced_toggle.configure(text="▾ Nâng cao / Advanced")
            else:
                self._email_advanced_frame.pack_forget()
                self._email_advanced_toggle.configure(text="▸ Nâng cao / Advanced")

        def _toggle_email_advanced(self):
            self._set_email_advanced_visible(not self._email_advanced_visible)

        def _on_email_changed(self, *_args):
            email = self._email_var.get().strip()
            preset = smtp_preset_for(email)
            if preset:
                host, port, use_tls = preset
                self._smtp_host_var.set(host)
                self._smtp_port_var.set(str(port))
                self._email_use_tls_var.set(use_tls)
                self._email_autodetect_var.set(
                    f"✓ Tự nhận cấu hình {host} / auto-detected"
                )
            else:
                self._email_autodetect_var.set("")
                if email and "@" in email:
                    self._set_email_advanced_visible(True)

        def _email_advanced_dict(self):
            host = self._smtp_host_var.get().strip()
            try:
                port = int(self._smtp_port_var.get().strip())
            except (ValueError, AttributeError):
                port = None
            return {
                "smtp_host": host,
                "port": port,
                "use_tls": self._email_use_tls_var.get(),
            }

        def _resolve_email(self):
            email = self._email_var.get().strip()
            password = self._email_password_var.get()
            advanced = self._email_advanced_dict() if self._email_advanced_visible else None
            return resolve_email_settings(email, password, advanced)

        def _email_unresolved_message(self):
            email = self._email_var.get().strip()
            password = self._email_password_var.get()
            if not email or not password:
                return "Điền email và mật khẩu trước / Enter email and password first"
            return (
                "Không rõ nhà cung cấp email — mở Nâng cao để nhập máy chủ / "
                "Unknown provider — open Advanced"
            )

        def _send_test_email(self):
            kwargs = self._resolve_email()
            if kwargs is None:
                self._email_result_var.set(self._email_unresolved_message())
                self._set_email_advanced_visible(True)
                return
            self._email_result_var.set("Đang gửi… / Sending…")

            def worker():
                from whosathere.config import EmailConfig

                cfg = EmailConfig(
                    enabled=True,
                    smtp_host=kwargs["smtp_host"],
                    smtp_port=kwargs["port"],
                    username=kwargs["username"],
                    to=kwargs["to"],
                    use_tls=kwargs["use_tls"],
                )
                try:
                    send_test_email(cfg, kwargs["password"])
                    msg = "✔ Gửi thành công / Sent OK"
                except Exception:
                    msg = (
                        "✖ Không gửi được — kiểm tra thông tin SMTP / "
                        "Send failed — check SMTP settings"
                    )
                self.root.after(0, lambda: self._email_result_var.set(msg))

            threading.Thread(target=worker, daemon=True).start()

        def _save_email(self):
            kwargs = self._resolve_email()
            if kwargs is None:
                self._email_result_var.set(self._email_unresolved_message())
                self._set_email_advanced_visible(True)
                return
            try:
                save_email_settings(**kwargs)
            except Exception:
                log.exception("failed to save email settings")
                self._email_result_var.set(
                    "Không lưu được — thử lại / Failed to save — try again"
                )
                return
            self._show_page(4)

        # ---------- page 4: done ----------

        def _build_page4(self):
            f = ttk.Frame(self._container)
            self._pages[4] = f

            nav = ttk.Frame(f)
            nav.pack(side="bottom", fill="x", pady=(8, 0))
            ttk.Button(nav, text="Quay lại / Back", command=lambda: self._show_page(3)).pack(
                side="left"
            )
            ttk.Button(
                nav, text="Hoàn tất & chạy / Finish & run", command=self._finish
            ).pack(side="right")

            scroll = _ScrollFrame(f)
            scroll.pack(fill="both", expand=True)
            c = scroll.body

            self._bi(c, "Hoàn tất!", "All set!", bold=True).pack(anchor="w", pady=(0, 12))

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
                self._bi(c, "• " + vi, en).pack(anchor="w", pady=3)

            self._autostart_var = tk.BooleanVar(value=False)
            ttk.Checkbutton(
                c,
                text="Khởi động cùng Windows / Start with Windows",
                variable=self._autostart_var,
            ).pack(anchor="w", pady=(16, 0))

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

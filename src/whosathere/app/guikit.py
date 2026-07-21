"""Shared tkinter chrome for the wizard and the faces manager.

Everything here used to be duplicated (or, worse, only existed in the
wizard): per-process DPI awareness, the window icon, and the scrollable
page container. Both GUIs now go through `prepare_root()` so they can't
drift apart again.

tkinter is imported at module scope, so this module must only ever be
imported from inside run_setup_wizard()/run_faces_manager() -- never at
module load time. Same convention as setup_wizard.py/faces_gui.py; it
keeps headless CI away from a display.
"""

import logging
import sys
import tkinter as tk
from tkinter import ttk

log = logging.getLogger(__name__)

# Tk's own notion of "1 inch" when it isn't told otherwise.
BASE_DPI = 96.0

_dpi_awareness_done = False


def enable_dpi_awareness() -> None:
    """Tell Windows this process scales its own UI. MUST be called before the
    first tk.Tk(), otherwise the OS bitmap-stretches the window: fonts render
    blurry and, worse, our pixel geometry/minsize no longer matches the real
    widget sizes, so tall pages overflow and the bottom nav bar gets pushed
    off-screen on any display at 125%/150% scaling.

    Idempotent and never raises -- a failure here just means we're back to the
    old stretched-but-working behaviour.
    """
    global _dpi_awareness_done
    if _dpi_awareness_done or sys.platform != "win32":
        return
    _dpi_awareness_done = True
    import ctypes

    try:
        # 1 == PROCESS_SYSTEM_DPI_AWARE. Per-monitor (2) isn't useful here:
        # Tk doesn't handle a mid-session DPI change anyway.
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()  # pre-8.1 fallback
        except Exception:
            log.exception("failed to set DPI awareness")


def scale_factor(root: tk.Misc) -> float:
    """How much bigger than 96-DPI this display is (1.0, 1.25, 1.5, ...).

    Only meaningful once enable_dpi_awareness() has run -- before that Windows
    lies to us and always reports 96.
    """
    try:
        return max(1.0, root.winfo_fpixels("1i") / BASE_DPI)
    except Exception:
        return 1.0


def apply_window_icon(root: tk.Tk) -> None:
    """Give `root` the WhoSatHere logo in its title bar / taskbar / Alt-Tab.

    Drawn with PIL via trayicon.draw_logo rather than loaded from
    assets/logo.ico, because the .ico isn't in the PyInstaller spec's `datas`
    and so doesn't exist in the frozen build -- and because sharing the
    drawing keeps the window icon, the tray icon and the .exe icon identical
    by construction.

    Never raises: a missing icon is cosmetic, not worth killing the window.
    """
    try:
        from PIL import ImageTk

        from whosathere.app.trayicon import draw_logo

        photo = ImageTk.PhotoImage(draw_logo(64))
        root.iconphoto(True, photo)
        # Tk keeps no reference to the image, so stash one on the widget or
        # it gets garbage-collected and the icon silently reverts.
        root._whosathere_icon = photo  # noqa: SLF001 - our own attribute
    except Exception:
        log.exception("failed to set window icon")


def prepare_root(
    root: tk.Tk, title: str, base_w: int, base_h: int, min_w: int, min_h: int
) -> float:
    """Title + logo icon + DPI-scaled geometry. Returns the scale factor so
    callers can scale their own pixel values (wraplengths, mainly).

    The geometry arguments are in 96-DPI pixels -- the size the window should
    look on a 100% display -- and get multiplied by the real scale here, so a
    150% display gets a 150% window instead of the same pixel box with 150%
    fonts crammed into it.
    """
    root.title(title)
    apply_window_icon(root)
    scale = scale_factor(root)
    try:
        # Point sizes ("Segoe UI", 11) are converted through this; without it
        # the fonts stay 96-DPI-sized in a now-larger window.
        root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72.0)
    except Exception:
        log.exception("failed to set tk scaling")
    root.geometry(f"{int(base_w * scale)}x{int(base_h * scale)}")
    root.minsize(int(min_w * scale), int(min_h * scale))
    return scale


class ScrollFrame(ttk.Frame):
    """Vertically scrollable container: a Canvas + inner Frame (`.body`)
    + a Scrollbar that only shows up when the content doesn't fit.

    Callers pack/grid their content into `.body`, not into this frame
    directly. Used to wrap each page's content area so tall content stays
    reachable when the window is small -- the fixed bottom nav bar
    (Back/Next/Finish, Cancel) must be packed BEFORE this frame so it
    reserves its height first and can never be clipped.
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

        # Wheel handling: bound on the TOPLEVEL, not on the canvas.
        # <MouseWheel> bubbles up the widget hierarchy, so one binding covers
        # every descendant including ones created later. The previous
        # canvas-<Enter>/<Leave> approach silently broke the wheel over the
        # actual content: Tk fires <Leave> on a parent when the pointer moves
        # onto a child, so hovering anything inside the page unbound it.
        self.winfo_toplevel().bind("<MouseWheel>", self._on_mousewheel, add="+")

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

    def reset_scroll(self):
        """Jump back to the top -- call when showing a page, so page 3 doesn't
        open half-scrolled just because page 2 was."""
        try:
            self._canvas.yview_moveto(0.0)
        except Exception:
            pass

    def _on_mousewheel(self, event):
        """Scroll only if the pointer is actually over this frame.

        Uses winfo_containing rather than event.widget because on Windows Tk
        delivers <MouseWheel> to the *focused* widget, which is often not the
        one under the cursor -- and because several ScrollFrames (one per
        wizard page) share this toplevel binding.
        """
        try:
            # The toplevel binding outlives this frame (a page can be rebuilt
            # and its old ScrollFrame destroyed), so stale bindings must
            # no-op rather than raise out of the event handler.
            if not self.winfo_exists():
                return
            w = self.winfo_containing(event.x_root, event.y_root)
        except Exception:
            return
        while w is not None:
            if w is self:
                self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
                return
            w = getattr(w, "master", None)

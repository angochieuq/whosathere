"""GUI dialog to manage enrolled faces: add, re-enroll, remove.

Reuses EnrollPanel (src/whosathere/app/enroll_panel.py) for the "Add face"
and "Re-enroll" flows instead of duplicating the wizard's live-preview
camera/scan logic, so the camera-error + privacy-settings-button handling
stays in one place.

tkinter (and, transitively via enroll_panel, PIL/cv2) are only imported
inside run_faces_manager(), which is never called from tests, so headless
CI never touches a display -- same convention as setup_wizard.py.
"""


def run_faces_manager(on_change=None) -> bool:
    """Show the faces manager dialog. Returns True if any enrolled face was
    added, re-enrolled, or removed during this session; False otherwise.
    `on_change`, if given, is called (with no arguments) once after each
    change so the caller can rebuild whatever depends on the owner store
    (e.g. the running agent's FaceMatcher).
    """
    import logging
    import tkinter as tk
    from tkinter import messagebox, simpledialog, ttk

    from whosathere.app.guikit import ScrollFrame, enable_dpi_awareness, prepare_root
    from whosathere.config import app_data_dir
    from whosathere.enroll.store import OwnerStore

    log = logging.getLogger(__name__)

    class _FacesApp:
        def __init__(self, root: tk.Tk):
            self.root = root
            self.changed = False
            self._active_panel = None
            self._store = OwnerStore(app_data_dir() / "owners.npz")

            # 96-DPI pixels; prepare_root scales them (and the fonts, and the
            # window icon) to the real display. Roomier than the old 440x440,
            # which left no headroom once the camera-error help text appeared.
            prepare_root(
                root,
                "WhoSatHere — Quản lý khuôn mặt / Manage faces",
                480,
                520,
                420,
                420,
            )
            root.protocol("WM_DELETE_WINDOW", self._on_close)

            self._container = ttk.Frame(root)
            self._container.pack(fill="both", expand=True, padx=16, pady=16)

            self._list_frame = ttk.Frame(self._container)
            self._enroll_frame = ttk.Frame(self._container)

            self._build_list_page()
            self._show_list()

        # ---------- list page ----------

        def _build_list_page(self):
            f = self._list_frame

            ttk.Label(
                f,
                text="Khuôn mặt đã đăng ký / Enrolled faces",
                font=("Segoe UI", 11, "bold"),
            ).pack(anchor="w", pady=(0, 8))

            # Two rows, and both packed BEFORE the listbox so they reserve
            # their height at the bottom first (packed after, a shrunken window
            # clips them away entirely).
            #
            # Close sits on its own row rather than side="right" on the action
            # row: all four bilingual labels in one row came to ~448px against
            # 448px of usable width, i.e. flush to the pixel, and the slightest
            # font or theme difference cut "Đóng / Close" off the right edge.
            # Horizontal overflow is unrecoverable -- the vertical scrolling
            # elsewhere in this window cannot reach it.
            close_row = ttk.Frame(f)
            close_row.pack(side="bottom", fill="x", pady=(8, 0))
            ttk.Button(close_row, text="Đóng / Close", command=self._on_close).pack(side="right")

            btns = ttk.Frame(f)
            btns.pack(side="bottom", fill="x", pady=(8, 0))

            self._listbox = tk.Listbox(f, height=10)
            self._listbox.pack(fill="both", expand=True)

            ttk.Button(btns, text="Thêm khuôn mặt / Add face", command=self._add_face).pack(
                side="left"
            )
            ttk.Button(btns, text="Đăng ký lại / Re-enroll", command=self._reenroll).pack(
                side="left", padx=(8, 0)
            )
            ttk.Button(btns, text="Xóa / Remove", command=self._remove).pack(
                side="left", padx=(8, 0)
            )

        def _refresh_list(self):
            self._names = self._store.names()
            try:
                counts = self._store.counts()
            except Exception:
                counts = {}
            self._listbox.delete(0, tk.END)
            for name in self._names:
                n = counts.get(name)
                label = f"{name} ({n})" if n is not None else name
                self._listbox.insert(tk.END, label)

        def _selected_name(self) -> str | None:
            sel = self._listbox.curselection()
            if not sel:
                return None
            return self._names[sel[0]]

        # ---------- page switching ----------

        def _show_list(self):
            if self._active_panel is not None:
                self._active_panel.leave()
                self._active_panel = None
            self._enroll_frame.pack_forget()
            for child in self._enroll_frame.winfo_children():
                child.destroy()
            self._refresh_list()
            self._list_frame.pack(fill="both", expand=True)

        def _show_enroll(self, name: str):
            from whosathere.app.enroll_panel import EnrollPanel

            self._list_frame.pack_forget()
            for child in self._enroll_frame.winfo_children():
                child.destroy()

            # Nav bar FIRST. Packed after the panel (as it used to be), pack
            # hands the panel its full requested height and leaves the nav
            # zero pixels on a short window -- the Cancel button vanished and
            # closing the window was the only way out.
            nav = ttk.Frame(self._enroll_frame)
            nav.pack(side="bottom", fill="x", pady=(12, 0))
            ttk.Button(nav, text="Hủy / Cancel", command=self._show_list).pack(side="left")

            # ...and everything above it scrolls, matching the wizard. Without
            # this the camera-error help text pushed the Start-scan button off
            # the bottom with no way to reach it.
            scroll = ScrollFrame(self._enroll_frame)
            scroll.pack(fill="both", expand=True)
            c = scroll.body

            ttk.Label(
                c,
                text=f"Đăng ký / Enroll: {name}",
                font=("Segoe UI", 11, "bold"),
            ).pack(anchor="w", pady=(0, 8))

            panel = EnrollPanel(
                c, self.root, self._store, fixed_name=name, on_saved=self._on_enroll_saved
            )
            panel.pack(fill="both", expand=False)
            self._active_panel = panel

            self._enroll_frame.pack(fill="both", expand=True)
            panel.enter()

        def _on_enroll_saved(self, name: str, n: int):
            self.changed = True
            self._notify_change()
            # brief pause so the user sees the "n/N — saved" confirmation
            self.root.after(400, self._show_list)

        def _notify_change(self):
            if on_change:
                try:
                    on_change()
                except Exception:
                    log.exception("faces manager on_change callback failed")

        # ---------- actions ----------

        def _add_face(self):
            name = simpledialog.askstring(
                "Thêm khuôn mặt / Add face", "Tên / Name:", parent=self.root
            )
            if name is None:
                return
            name = name.strip()
            if not name:
                return
            self._show_enroll(name)

        def _reenroll(self):
            name = self._selected_name()
            if name is None:
                messagebox.showinfo(
                    "Đăng ký lại / Re-enroll",
                    "Chọn một tên trước / Select a name first",
                    parent=self.root,
                )
                return
            if not messagebox.askyesno(
                "Đăng ký lại / Re-enroll",
                f"Xóa và đăng ký lại '{name}'?\nRemove and re-enroll '{name}'?",
                parent=self.root,
            ):
                return
            try:
                self._store.remove(name)
            except Exception:
                log.exception("failed to remove face before re-enroll")
            self.changed = True
            self._notify_change()
            self._show_enroll(name)

        def _remove(self):
            name = self._selected_name()
            if name is None:
                messagebox.showinfo(
                    "Xóa / Remove", "Chọn một tên trước / Select a name first", parent=self.root
                )
                return
            if not messagebox.askyesno(
                "Xóa / Remove", f"Xóa '{name}'?\nRemove '{name}'?", parent=self.root
            ):
                return
            try:
                removed = self._store.remove(name)
            except Exception:
                log.exception("failed to remove face")
                removed = False
            if removed:
                self.changed = True
                self._refresh_list()
                self._notify_change()

        def _on_close(self):
            if self._active_panel is not None:
                self._active_panel.leave()
                self._active_panel = None
            self.root.destroy()

    enable_dpi_awareness()  # must precede the first tk.Tk()
    root = tk.Tk()
    app = _FacesApp(root)
    try:
        root.mainloop()
    finally:
        if app._active_panel is not None:
            app._active_panel.leave()
    return app.changed

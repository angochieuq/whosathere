"""Small settings dialog opened from the tray: machine name and how long a
stranger must stay in view before an alert."""


def save_general_settings(device_name: str, min_presence_s: str, config_path=None) -> None:
    """Validate and persist the dialog's fields. Raises ValueError on a bad
    number so the dialog can show it. Kept out of the Tk code to be testable."""
    from whosathere.config import load_config, save_config

    seconds = float(min_presence_s.strip().replace(",", "."))
    if not 0 <= seconds <= 600:
        raise ValueError(seconds)
    cfg = load_config(config_path)
    cfg.device_name = device_name.strip()
    cfg.min_presence_s = seconds
    save_config(cfg, config_path)


def run_settings(on_change=None) -> bool:
    """Show the dialog. Returns True if settings were saved; `on_change` is
    called after a save so the running agent can pick the values up."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    from whosathere.app.guikit import enable_dpi_awareness, prepare_root
    from whosathere.config import load_config

    cfg = load_config()
    saved = False

    enable_dpi_awareness()  # must precede the first tk.Tk()
    root = tk.Tk()
    prepare_root(root, "WhoSatHere — Cài đặt / Settings", 420, 230, 360, 200)
    f = ttk.Frame(root)
    f.pack(fill="both", expand=True, padx=16, pady=16)

    name_var = tk.StringVar(value=cfg.device_name)
    secs_var = tk.StringVar(value=f"{cfg.min_presence_s:g}")

    ttk.Label(f, text="Tên máy (hiện trong cảnh báo) / Device name").pack(anchor="w")
    ttk.Entry(f, textvariable=name_var, width=30).pack(anchor="w", pady=(2, 12))
    ttk.Label(
        f, text="Chỉ báo khi người lạ ở lại ít nhất (giây, 0–600)\nAlert only after a stranger stays (seconds)"
    ).pack(anchor="w")
    ttk.Spinbox(f, from_=0, to=600, increment=5, textvariable=secs_var, width=8).pack(
        anchor="w", pady=(2, 12)
    )

    def save():
        nonlocal saved
        try:
            save_general_settings(name_var.get(), secs_var.get())
        except ValueError:
            messagebox.showerror("WhoSatHere", "Số giây phải từ 0 đến 600 / Seconds must be 0–600", parent=root)
            return
        saved = True
        if on_change:
            on_change()
        root.destroy()

    nav = ttk.Frame(f)
    nav.pack(side="bottom", fill="x")
    ttk.Button(nav, text="Lưu / Save", command=save).pack(side="right")
    ttk.Button(nav, text="Huỷ / Cancel", command=root.destroy).pack(side="right", padx=(0, 8))

    root.mainloop()
    return saved

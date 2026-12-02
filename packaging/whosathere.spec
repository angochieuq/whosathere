# PyInstaller onedir build: pyinstaller packaging/whosathere.spec
#
# PyInstaller cannot cross-compile: run it on the OS you are building for.
# On macOS it additionally wraps the output in dist/WhoSatHere.app.
#
# Produces dist/whosathere/ containing two exes that share one set of
# frozen libs (no .exe suffix on macOS / Linux):
#   whosathere.exe      windowed (console=False) - double-click to run,
#                        also what autostart points at.
#   whosathere-cli.exe   console (console=True) - enroll / calibrate /
#                        set-telegram-token / autostart, so users get a
#                        terminal with stdout/stderr instead of nothing.
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

import sys

PLATFORM_IMPORTS = {
    "win32": ["pystray._win32", "keyring.backends.Windows"],
    "darwin": ["pystray._darwin", "keyring.backends.macOS"],
}.get(
    sys.platform,
    # Linux: pystray picks the first tray backend that imports at runtime.
    ["pystray._appindicator", "pystray._gtk", "pystray._xorg", "keyring.backends.SecretService"],
)
# .ico is the Windows format; macOS gets its icon from the .app bundle below.
ICON = "../assets/logo.ico" if sys.platform == "win32" else None

hiddenimports = [
    *PLATFORM_IMPORTS,
    *collect_submodules("insightface"),
    *collect_submodules("onnxruntime"),
]

datas = [
    *collect_data_files("insightface"),
    *collect_data_files("onnxruntime"),
]

a = Analysis(
    ["../src/whosathere/__main__.py"],
    pathex=["../src"],
    hiddenimports=hiddenimports,
    datas=datas,
)
pyz = PYZ(a.pure)

exe_gui = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="whosathere",
    console=False,
    icon=ICON,
)
exe_cli = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="whosathere-cli",
    console=True,
    icon=ICON,
)
coll = COLLECT(
    exe_gui,
    exe_cli,
    a.binaries,
    a.datas,
    name="whosathere",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="WhoSatHere.app",
        bundle_identifier="com.whosathere.agent",
        version="1.1",
        info_plist={
            # Without this string macOS kills the app the moment it opens the camera.
            "NSCameraUsageDescription": "WhoSatHere watches the webcam for unrecognised faces.",
            "LSUIElement": True,  # menu-bar app: no Dock icon
        },
    )

# Ship the uninstaller at the root of the onedir output, next to the exes.
# COLLECT datas would bury it under _internal/, so copy it in directly —
# a .spec file is plain Python and SPECPATH/DISTPATH are provided globals.
if sys.platform == "win32":
    import shutil
    from pathlib import Path

    shutil.copy(
        Path(SPECPATH) / "uninstall.bat",
        Path(DISTPATH) / "whosathere" / "Uninstall.bat",
    )

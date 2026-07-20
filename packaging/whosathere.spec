# PyInstaller onedir build: pyinstaller packaging/whosathere.spec
#
# Produces dist/whosathere/ containing two exes that share one set of
# frozen libs:
#   whosathere.exe      windowed (console=False) - double-click to run,
#                        also what autostart points at.
#   whosathere-cli.exe   console (console=True) - enroll / calibrate /
#                        set-telegram-token / autostart, so users get a
#                        terminal with stdout/stderr instead of nothing.
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hiddenimports = [
    "pystray._win32",
    "keyring.backends.Windows",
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
    icon="../assets/logo.ico",
)
exe_cli = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="whosathere-cli",
    console=True,
    icon="../assets/logo.ico",
)
coll = COLLECT(
    exe_gui,
    exe_cli,
    a.binaries,
    a.datas,
    name="whosathere",
)

# Ship the uninstaller at the root of the onedir output, next to the exes.
# COLLECT datas would bury it under _internal/, so copy it in directly —
# a .spec file is plain Python and SPECPATH/DISTPATH are provided globals.
import shutil
from pathlib import Path

shutil.copy(
    Path(SPECPATH) / "uninstall.bat",
    Path(DISTPATH) / "whosathere" / "Uninstall.bat",
)

# PyInstaller onedir build: pyinstaller packaging/whosathere.spec
a = Analysis(
    ["../src/whosathere/__main__.py"],
    pathex=["../src"],
    hiddenimports=["pystray._win32", "keyring.backends.Windows"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, name="whosathere", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="whosathere")

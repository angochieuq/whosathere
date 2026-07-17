def test_faces_gui_module_does_not_import_tkinter():
    """Importing whosathere.app.faces_gui must stay headless-safe; tkinter
    (and, transitively via enroll_panel, PIL/cv2) are only pulled in inside
    run_faces_manager(), not at module load time. Runs in a subprocess for a
    clean sys.modules, mirroring the same check for setup_wizard.py."""
    import subprocess
    import sys

    code = "import sys; import whosathere.app.faces_gui; print('tkinter' in sys.modules)"
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "False"

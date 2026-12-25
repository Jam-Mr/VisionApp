"""Launch the desktop collection and annotation workspace."""

import sys
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from app.gui.workspace import Workspace
from app.gui.theme import app_icon


def main():
    if sys.platform == "win32":
        import ctypes
        # Give the taskbar a separate identity from the Python interpreter.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VisionStudio.Desktop")
    app = QApplication(sys.argv)
    app.setApplicationName("Vision Studio")
    app.setWindowIcon(app_icon())
    window = Workspace(settings=QSettings("Vision Studio", "Vision Studio"))
    window.startup(sys.argv[1] if len(sys.argv) > 1 else None)
    window.show()
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())

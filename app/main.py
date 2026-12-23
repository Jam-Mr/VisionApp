"""Launch the desktop collection and annotation workspace."""

import sys
from PySide6.QtWidgets import QApplication
from app.gui.workspace import Workspace


def main():
    app = QApplication(sys.argv)
    window = Workspace()
    window.show()
    if len(sys.argv) > 1:
        window.open_project(sys.argv[1])
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())

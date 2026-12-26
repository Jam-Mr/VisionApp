"""Create a project in a new child folder without reusing existing paths."""
import os
from pathlib import Path
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QVBoxLayout,
)

from app.gui.disabled_help import explain
from app.gui.i18n import tr


def valid_name(name):
    """Keep project folder names portable, including Windows device aliases."""
    stem = name.partition(".")[0].rstrip()
    return bool(name and name == name.strip() and not name.endswith(".")
                and not re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
                and not re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]",
                                     stem, re.IGNORECASE)
                and len(name.encode("utf-16-le")) <= 510)


class NewProjectDialog(QDialog):
    def __init__(self, workspace, parent_folder):
        super().__init__(workspace)
        self.setProperty("uiLanguage", workspace.property("uiLanguage"))
        self.setWindowTitle(tr(self, "New project"))
        self.setAttribute(Qt.WA_DeleteOnClose)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        self.name = QLineEdit()
        self.name.setAccessibleName(tr(self, "Project name"))
        layout.addWidget(QLabel(self.name.accessibleName()))
        layout.addWidget(self.name)
        self.location = QLineEdit(str(parent_folder))
        self.location.setAccessibleName(tr(self, "Parent folder"))
        layout.addWidget(QLabel(self.location.accessibleName()))
        row = QHBoxLayout()
        row.addWidget(self.location, 1)
        self.browse = QPushButton(tr(self, "Browse"))
        self.browse.setAutoDefault(False)
        self.browse.clicked.connect(self.choose)
        row.addWidget(self.browse)
        layout.addLayout(row)
        self.preview = QPlainTextEdit()
        self.preview.setAccessibleName(tr(self, "New project folder"))
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(82)
        layout.addWidget(QLabel(self.preview.accessibleName()))
        layout.addWidget(self.preview)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.PlainText)
        self.error.setObjectName("warning")
        layout.addWidget(self.error)
        actions = QHBoxLayout()
        actions.addStretch()
        self.cancel = QPushButton(tr(self, "Cancel"))
        self.cancel.setAutoDefault(False)
        self.cancel.clicked.connect(self.reject)
        self.create = QPushButton(tr(self, "Create"))
        self.create.setObjectName("primary")
        self.create.setDefault(True)
        self.create.clicked.connect(self.submit)
        actions.addWidget(self.cancel)
        actions.addWidget(self.create)
        layout.addLayout(actions)
        self.name.textChanged.connect(self.validate)
        self.location.textChanged.connect(self.validate)
        self.validate()
        self.resize(min(520, workspace.width() - 32), self.sizeHint().height())
        self.name.setFocus()

    def choose(self):
        folder = QFileDialog.getExistingDirectory(
            self, tr(self, "Choose parent folder"), self.location.text())
        if folder:
            self.location.setText(folder)

    def validate(self):
        name = self.name.text()
        folder = Path(self.location.text())
        target = None
        message = ""
        if not name.strip():
            message = tr(self, "Enter a project name.")
        elif not valid_name(name):
            message = tr(self, "Choose a valid folder name without reserved names, paths or trailing dots.")
        elif not folder.is_absolute():
            message = tr(self, "Choose an existing parent folder using its full path.")
        else:
            try:
                target = folder.resolve(strict=True) / name
                if not target.parent.is_dir():
                    message = tr(self, "Choose an existing parent folder using its full path.")
                elif os.path.lexists(target):
                    message = tr(self, "This name is already in use. Choose another name or location.")
                elif not os.access(target.parent, os.W_OK | os.X_OK):
                    message = tr(self, "Cannot write to this folder. Choose another location.")
            except (OSError, RuntimeError, ValueError):
                message = tr(self, "Choose an existing parent folder using its full path.")
        self.preview.setPlainText(str(target) if target else "")
        self.error.setText(message)
        explain(self.create, self.error)
        self.create.setEnabled(not message)
        return None if message else target

    def submit(self):
        target = self.validate()
        if target is None:
            return
        if self.parent().busy:
            self.error.setText(tr(self, "Wait for the current task to finish."))
            return
        if self.parent().open_project(target, create=True, on_error=self.creation_error):
            self.accept()

    def creation_error(self, error):
        if isinstance(error, PermissionError):
            message = tr(self, "Cannot write to this folder. Choose another location.")
        elif isinstance(error, FileExistsError):
            message = tr(self, "This name is already in use. Choose another name or location.")
        else:
            message = tr(self, "Could not create the project. {0}", str(error))
        self.error.setText(message)

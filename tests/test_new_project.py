"""Exercise project creation through both desktop entry points."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QFileDialog

from app.core.project import Project
from app.gui.new_project import NewProjectDialog, valid_name
from app.gui.workspace import Workspace


@pytest.fixture
def workspace(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Workspace(settings=QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat))
    window.show()
    app.processEvents()
    try:
        yield window
    finally:
        window.close()


def test_portable_names():
    for name in ("", "  ", ".", "..", " N", "name ", "name.", "con", "AUX.log", "COM1",
                 "Lpt9.txt", "nul .jpg", "COM²", "CONOUT$", "a/b", "a\\b", "a:b", "x?",
                 "a|b", "<x>", "x*", 'a"b', "a\x01b", "x" * 256):
        assert not valid_name(name), name
    assert valid_name("Қызылорда 2026")
    assert valid_name("Computer vision 2.0")


def test_start_and_sidebar_creation(workspace, tmp_path, monkeypatch):
    window = workspace
    folder = tmp_path / "Мои проекты"
    folder.mkdir()
    calls = []
    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        lambda *args: calls.append(args) or str(folder))
    window.language.setCurrentIndex(2)
    window.appearance.setCurrentIndex(2)
    window.launch_new.click()
    dialog = QApplication.activeModalWidget()
    assert isinstance(dialog, NewProjectDialog) and not calls
    assert dialog.create.text() == "Создать" and not dialog.create.isEnabled()
    dialog.browse.click()
    assert len(calls) == 1
    name = "Модель машин 1"
    target = folder / name
    dialog.name.setText(name)
    assert dialog.preview.toPlainText() == str(target)
    assert not target.exists()
    dialog.create.click()
    assert window.store.project.root == target
    assert Project.open(target).name == name
    assert (target / "project.json").is_file() and window.store.project.database.is_file()
    assert window.settings.value("lastProject") == str(target)
    window.language.setCurrentIndex(1)
    window.appearance.setCurrentIndex(1)
    window.sidebar_new.click()
    second = QApplication.activeModalWidget()
    assert second.create.text() == "Жасау"
    assert second.location.text() == str(folder)
    second.name.setText("Жаңа жоба")
    second.create.click()
    assert window.recent[:2] == [str(folder / "Жаңа жоба"), str(target)]
    assert len(window.recent_menu.actions()) == 1
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(target))
    window.choose()
    assert window.store.project.root == target


def test_errors_preserve_data_and_allow_correction(workspace, tmp_path, monkeypatch):
    window = workspace
    window.launch_new.click()
    dialog = QApplication.activeModalWidget()
    dialog.location.setText(str(tmp_path / "missing"))
    dialog.name.setText("candidate")
    assert not dialog.create.isEnabled() and dialog.error.text()
    dialog.location.setText(str(tmp_path))
    assert dialog.create.isEnabled()
    existing = tmp_path / "candidate"
    existing.mkdir()
    dialog.create.click()
    assert dialog.isVisible() and dialog.error.text()
    assert not list(existing.iterdir())
    sentinel = existing / "keep.txt"
    sentinel.write_text("original")
    dialog.name.setText("CON.txt")
    assert not dialog.create.isEnabled()
    dialog.name.setText("candidate")
    assert not dialog.create.isEnabled() and sentinel.read_text() == "original"
    dialog.name.setText("retry")
    with monkeypatch.context() as patch:
        def deny(path):
            raise PermissionError(path)
        patch.setattr(Project, "create", deny)
        dialog.create.click()
        assert "Cannot write" in dialog.error.text() and dialog.isVisible()
    assert window.store is None and not window.recent
    dialog.create.click()
    assert window.store.project.root == tmp_path / "retry"


def test_cancel_and_busy_guard(workspace, tmp_path):
    window = workspace
    window.set_busy(True)
    window.create()
    assert QApplication.activeModalWidget() is None
    window.set_busy(False)
    window.launch_new.click()
    dialog = QApplication.activeModalWidget()
    dialog.location.setText(str(tmp_path))
    dialog.name.setText("discard")
    window.set_busy(True)
    dialog.create.click()
    assert dialog.isVisible() and dialog.error.text()
    window.set_busy(False)
    dialog.cancel.click()
    assert not (tmp_path / "discard").exists()
    assert window.store is None and not window.settings.contains("lastProject")

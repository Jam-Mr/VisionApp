"""Desktop language, appearance and institutional artwork checks."""
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from app.gui.i18n import KK, RU, quantity, say
from app.gui.workspace import Workspace


def test_russian_catalog():
    assert KK.keys() == RU.keys()
    for key, text in RU.items():
        assert text.strip()
        pattern = r"{[^}]+}|%[vm]"
        assert sorted(re.findall(pattern, key)) == sorted(re.findall(pattern, text)), key


def test_languages_themes_and_about(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("app.gui.about.LOGOS", tmp_path)
    settings = QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat)
    window = Workspace(settings=settings)
    window.show()
    seen = []
    credits = []

    def inspect_dialog():
        dialog = app.activeModalWidget()
        dialog.credits_button.click()
        browser = dialog.credits
        credits.append((browser.isVisible(), browser.accessibleName(), browser.toPlainText(),
                        browser.toHtml(), browser.openExternalLinks()))
        dialog.credits_button.click()
        labels = dialog.findChildren(QLabel)
        sizes = [x.pixmap().size() for x in labels if x.objectName() == "logoPlate"]
        seen.append((dialog.windowTitle(), [x.text() for x in labels], sizes))
        dialog.accept()

    try:
        assert [window.language.itemText(i) for i in range(3)] == ["English", "Қазақша", "Русский"]
        say(window.message, "Frame {0}", 21)
        for language, title in enumerate(("About", "Бағдарлама туралы", "О программе")):
            window.language.setCurrentIndex(language)
            for index, theme in enumerate(("graphite", "light", "ubuntu")):
                window.appearance.setCurrentIndex(index)
                app.processEvents()
                assert window.property("theme") == theme
                QTimer.singleShot(0, inspect_dialog)
                window.launch_about.click()
                assert seen[-1][0] == title
                visible, caption, body, html, links = credits[-1]
                assert visible and links
                assert caption == ("Third-party models and credits", "Сыртқы модельдер және авторлары",
                                   "Сторонние модели и авторы")[language]
                assert ("Experimental prompt-free", "тәжірибелік модель", "Экспериментальная модель")[language] in body
                assert "Ao Wang" in body and "Muhammet Esat Kalfaoglu" in body
                assert "AutoAnnotationModels/yoloe-26m-seg-pf.pt" in body
                assert "mobileclip2_b.ts" in body and "yoloe-26m-seg.pt" in body
                assert "AGPL-3.0 / Enterprise" in body
                for url in ("github.com/THU-MIG/yoloe", "arxiv.org/abs/2606.03748",
                            "docs.ultralytics.com/models/yoloe/", "www.ultralytics.com/license"):
                    assert f'href="https://{url}"' in html
        assert seen[-1][1].count("Нет эмблемы") == 2
        assert window.message.text() == "Кадр 21"
        assert "перекрывающих" in window.detection.iou.toolTip()
        assert "#ff7744" in window.styleSheet()
        for n, suffix in [(1, "рамка"), (2, "рамки"), (11, "рамок"), (21, "рамка"), (112, "рамок")]:
            assert quantity(window, n, "{0} box", "{0} boxes") == f"{n} {suffix}"
        question = QMessageBox(QMessageBox.Question, "QA", "QA", QMessageBox.Yes | QMessageBox.No, window)
        question.show()
        app.processEvents()
        assert question.button(QMessageBox.Yes).text() == "Да"
        assert question.button(QMessageBox.No).text() == "Нет"
        question.reject()
        window.resize(500, 640)
        app.processEvents()
        assert window.width() == 500
        window.open_project(tmp_path / "Demo", create=True)
        image = QImage(120, 40, QImage.Format_RGB32)
        image.fill(0)
        assert image.save(str(tmp_path / "college.png"))
        (tmp_path / "region.png").write_bytes(b"invalid")
        QTimer.singleShot(0, inspect_dialog)
        window.about_button.click()
        assert len(seen[-1][2]) == 1
        assert image.save(str(tmp_path / "region.png"))
        QTimer.singleShot(0, inspect_dialog)
        window.about_button.click()
        assert len(seen[-1][2]) == 2
        for size in seen[-1][2]:
            assert abs(size.width() - 3 * size.height()) <= 2
    finally:
        window.close()
    restored = Workspace(settings=settings)
    try:
        assert restored.language.currentData() == "ru"
        assert restored.appearance.currentData() == "ubuntu"
        assert restored.collect.text() == "Сбор данных"
    finally:
        restored.close()

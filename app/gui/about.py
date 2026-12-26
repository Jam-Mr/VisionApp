"""Institutional marks and external model credits."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from app.gui.i18n import tr
from app.gui.theme import STYLE_LOGO, chart_colors

LOGOS = Path(__file__).with_name("logos")


def read_logo(path):
    if not path.is_file():
        return QPixmap()
    reader = QImageReader(str(path), b"png")
    reader.setAutoDetectImageFormat(False)
    size = reader.size()
    if size.isEmpty() or max(size.width(), size.height()) > 4096:
        return QPixmap()
    image = reader.read()
    if image.isNull():
        return QPixmap()
    return QPixmap.fromImage(image).scaled(136, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class AboutDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setProperty("uiLanguage", parent.window().property("uiLanguage"))
        self.setWindowTitle(tr(self, "About"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        title = QLabel("Vision Studio")
        title.setObjectName("title")
        layout.addWidget(title)
        row = QHBoxLayout()
        row.setSpacing(16)
        layout.addLayout(row)
        for key, caption in (("college", "College"), ("region", "Region")):
            column = QVBoxLayout()
            row.addLayout(column)
            label = QLabel(tr(self, caption))
            label.setAlignment(Qt.AlignCenter)
            column.addWidget(label)
            plate = QLabel()
            plate.setFixedSize(168, 108)
            plate.setAlignment(Qt.AlignCenter)
            plate.setAccessibleName(label.text())
            image = read_logo(LOGOS / f"{key}.png")
            if image.isNull():
                plate.setObjectName("panel")
                plate.setText(tr(self, "Logo unavailable"))
            else:
                plate.setObjectName("logoPlate")
                plate.setStyleSheet(STYLE_LOGO)
                plate.setPixmap(image)
            column.addWidget(plate)
        self.credits_button = QPushButton(tr(self, "Third-party models and credits"))
        self.credits_button.setCheckable(True)
        layout.addWidget(self.credits_button)
        self.credits = QTextBrowser()
        self.credits.setAccessibleName(self.credits_button.text())
        self.credits.setOpenExternalLinks(True)
        self.credits.setFixedHeight(min(260, max(120, self.screen().availableGeometry().height() - 440)))
        self.credits.hide()
        layout.addWidget(self.credits)
        self.credits_button.toggled.connect(self.toggle_credits)
        close = QPushButton(tr(self, "Close"))
        close.clicked.connect(self.accept)
        layout.addWidget(close, 0, Qt.AlignRight)
        self.resize(468, self.sizeHint().height())

    def toggle_credits(self, expanded):
        if expanded:
            # Use only fixed publisher URLs. Keep the binary download out of the dialog.
            color = chart_colors(self.parent())[4]
            self.credits.document().setDefaultStyleSheet(
                f"a {{ color: {color}; text-decoration: underline; }}")
            self.credits.setHtml(f"""
                <b>{tr(self, "Optional auto-annotation")}</b><br>
                <a href="https://github.com/apple/ml-mobileclip">{tr(self, "Text prompts · YOLOE-26 and Apple MobileCLIP 2")}</a><br>
                yoloe-26m-seg.pt · mobileclip2_b.ts<br>
                <a href="https://github.com/ultralytics/CLIP">OpenAI CLIP · Ultralytics</a>
                <p>AutoAnnotationModels/yoloe-26m-seg-pf.pt<br>
                {tr(self, "Experimental prompt-free model · Ultralytics 8.4.260. Review every suggestion.")}
                <p><a href="https://github.com/THU-MIG/yoloe">{tr(self, "Original YOLOE research")}</a>
                · ICCV 2025<br>
                Ao Wang, Lihao Liu, Hui Chen, Zijia Lin, Jungong Han, Guiguang Ding</p>
                <p><a href="https://arxiv.org/abs/2606.03748">{tr(self, "YOLO26 paper")}</a>
                · 2026<br>
                Glenn Jocher, Jing Qiu, Mengyu Liu, Shuai Lyu, Fatih Cagatay Akyon, Muhammet Esat Kalfaoglu</p>
                <p>{tr(self, "Implementation and checkpoint publisher")} ·
                <a href="https://docs.ultralytics.com/models/yoloe/">Ultralytics</a><br>
                <a href="https://www.ultralytics.com/license">{tr(self, "License options")}</a>
                · AGPL-3.0 / Enterprise</p>
                {tr(self, "Third-party models and libraries have separate terms. Check your obligations before distribution.")}
            """)
        center = self.frameGeometry().center()
        self.credits.setVisible(expanded)
        self.layout().activate()
        self.resize(self.width(), self.sizeHint().height())
        frame = self.frameGeometry()
        frame.moveCenter(center)
        screen = self.screen().availableGeometry()
        frame.moveTop(max(screen.top(), min(frame.top(), screen.bottom() - frame.height() + 1)))
        self.move(frame.topLeft())
        if expanded:
            self.credits.setFocus()

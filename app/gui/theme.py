"""Shared workstation styling and gallery selection marks."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QStyle, QStyledItemDelegate


CANVAS = "#000000"
PANEL = "#242529"
TEXT = "#f4f4f5"
MUTED = "#b7b8bf"
ACCENT = "#ffbb45"
GRID = "#414247"

def contrasting_ink(color):
    """Choose black or white using linear sRGB relative luminance."""
    def linear(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = map(linear, QColor(color).getRgbF()[:3])
    light = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return QColor(Qt.black if light > 0.179 else Qt.white)


def class_swatch(color):
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(contrasting_ink(color))
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(1, 1, 14, 14, 4, 4)
    return QIcon(pixmap)


STYLE = """
QWidget {background:#1c1d20; color:#f4f4f5; font:14px "Segoe UI"}
QWidget#rail {background:#141518; border-right:1px solid #343539}
QLabel, QCheckBox, QSlider {background:transparent}
QLabel#title {font-size:24px; font-weight:600}
QLabel#brand {font-size:18px; font-weight:600}
QLabel#heading {font-weight:600; font-size:16px}
QLabel#hint {color:#b7b8bf; font-size:13px}
QLabel#path {background:#141518; padding:8px; border-radius:4px}
QPushButton, QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background:#303135; border:1px solid #494a50; padding:6px 12px; border-radius:8px; min-height:20px
}
QComboBox {padding-right:32px; min-height:20px}
QComboBox::drop-down {
    subcontrol-origin:padding; subcontrol-position:right center;
    right:4px; width:24px; height:24px; border:0; border-radius:6px; background:transparent
}
QComboBox::down-arrow, QAbstractSpinBox::down-arrow {
    image:url("@icons/down.svg"); width:16px; height:16px
}
QComboBox::down-arrow:on {image:url("@icons/up.svg"); top:0; left:0}
QAbstractSpinBox::up-arrow {image:url("@icons/up.svg"); width:16px; height:16px}
QSpinBox, QDoubleSpinBox {padding-right:56px; min-height:20px}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {
    subcontrol-origin:padding; subcontrol-position:right center;
    width:24px; height:24px; border:0; border-radius:6px; background:transparent
}
QAbstractSpinBox::up-button {right:4px}
QAbstractSpinBox::down-button {right:28px}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover,
QComboBox::drop-down:hover {background:#515256}
QAbstractSpinBox::up-button:pressed, QAbstractSpinBox::down-button:pressed {background:transparent}
QAbstractSpinBox::up-arrow:off {image:url("@icons/up-muted.svg")}
QAbstractSpinBox::down-arrow:off {image:url("@icons/down-muted.svg")}
QCheckBox {spacing:10px; min-height:32px; color:#f4f4f5}
QCheckBox:disabled {color:#adb5ba}
QCheckBox::indicator {
    width:18px; height:18px; border:2px solid #98a4a9; border-radius:5px; background:#141518
}
QCheckBox::indicator:checked {
    image:url("@icons/check.svg"); background:#ffbb45; border-color:#ffbb45
}
QCheckBox::indicator:hover, QCheckBox::indicator:focus {border-color:white}
QCheckBox::indicator:disabled {border-color:#687074}
QCheckBox::indicator:checked:disabled {background:#859b97}
QPushButton:hover {background:#414247}
QPushButton:pressed {background:#252729}
QPushButton#primary:enabled {background:#ffbb45; border-color:#ffbb45; color:#201709; font-weight:600}
QPushButton#primary:hover:enabled {background:#ffcf7a}
QPushButton#stage {text-align:left; padding:6px 12px; background:transparent; border-color:transparent}
QPushButton#stage:hover {background:#292a2e}
QPushButton#stage:checked {color:#ffbf54; background:#40321e; font-weight:600}
QPushButton:disabled {color:#969ca1; background:#252629; border-color:#343739}
QListWidget, QGraphicsView {background:#101113; border:1px solid #343539; border-radius:6px}
QListWidget {padding:4px}
QListWidget::item {padding:6px; border-radius:4px}
QListWidget::item:hover {background:#292a2e}
QListWidget::item:selected {background:#49391e; color:white}
QProgressBar {background:#141518; border:0; text-align:center}
QProgressBar::chunk {background:#895b12}
QPushButton:focus, QPushButton#stage:focus, QListWidget:focus, QComboBox:focus,
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {border-color:#ffbd48}
QWidget#header {background:#141518; border-bottom:1px solid #343539}
QWidget#header QComboBox {min-width:76px; padding-left:10px}
QTabWidget::pane {border:0; padding-top:8px}
QTabBar::tab {padding:8px 12px; color:#b7b8bf; border-bottom:2px solid transparent}
QTabBar::tab:selected {color:#f4f4f5; border-bottom-color:#ffbb45}
QTabBar::tab:hover {background:#303135}
QWidget#review {background:#40321e; border-radius:8px}
QLabel#warning {color:#ffbf54}
QWidget#panel QPushButton {padding-left:8px; padding-right:8px}
QPushButton#stage:disabled {background:transparent; border-color:transparent}
QPushButton#windowButton, QPushButton#closeWindow {
    background:#303135; border:1px solid #494a50; border-radius:6px;
    color:#f4f4f5; padding:0; font-size:16px
}
QPushButton#windowButton:hover {background:#414247}
QPushButton#closeWindow:hover {background:#b83a3a; color:#ffffff}
QPushButton#windowButton:pressed, QPushButton#closeWindow:pressed {background:#242529}
QPushButton#windowButton:focus, QPushButton#closeWindow:focus {border-color:#ffbd48}
QWidget#panel {background:#242529; border:1px solid #38393e; border-radius:12px}
QWidget#projectActions {background:#1e1f23; border:1px solid #343539; border-radius:8px}
QWidget#projectActions QPushButton {background:transparent; border-color:transparent; padding:5px 6px; text-align:left}
QWidget#projectActions QPushButton:hover {background:#303136; border-color:#494a50}
QWidget#projectActions QPushButton#recentProjects, QPushButton#recentProjects {padding-right:28px}
QPushButton::menu-indicator {subcontrol-origin:border; subcontrol-position:center right; image:url("@icons/down.svg"); width:16px; height:16px; right:6px}
QMenu {background:#242529; border:1px solid #494a50; padding:4px}
QMenu::item {padding:8px 16px; border-radius:4px}
QMenu::item:selected {background:#49391e; color:#ffbf54}
QLabel#launchTitle {font-size:44px; font-weight:600}
QLabel#intro {font-size:17px; color:#c6c7cc}
QLabel#step {color:#ffbb45; font:16px "Consolas"}
QGraphicsView {background:#000000}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {background:#17181b}
QComboBox QAbstractItemView {selection-background-color:#49391e; selection-color:#ffffff}
QPushButton#primary:focus {border:2px solid #ffffff; padding:5px 11px}
QProgressBar {min-height:16px; border-radius:4px}
QProgressBar::chunk {border-radius:4px}

QPlainTextEdit {background:#101113; border:0; padding:8px; font:13px Consolas, monospace}
QScrollBar {background:#222629; margin:0}
QScrollBar:vertical {width:16px}
QScrollBar:horizontal {height:16px}
QScrollBar::handle {background:#62636a; border-radius:6px; margin:2px}
QScrollBar::handle:vertical {min-height:32px}
QScrollBar::handle:horizontal {min-width:32px}
QScrollBar::handle:hover {background:#ffbb45}
QScrollBar::add-line, QScrollBar::sub-line {width:0; height:0}
QScrollBar::add-page, QScrollBar::sub-page {background:transparent}
        """.replace("@icons", Path(__file__).resolve().with_name("icons").as_posix())


LIGHT = STYLE + """
QMenu {background:#ffffff; color:#202329; border-color:#c6cad1}
QMenu::item:selected {background:#ffedcc; color:#693b00}
QWidget {background:#f2f3f5; color:#202329}
QWidget#header, QWidget#rail, QWidget#panel, QWidget#projectActions {
    background:#ffffff; border-color:#d9dce1
}
QLabel, QSlider, QCheckBox {background:transparent; color:#202329}
QLabel#hint, QLabel#intro, QTabBar::tab {color:#535c68}
QLabel#step, QLabel#warning {color:#834800}
QLabel#path, QPlainTextEdit {background:#f7f8fa; color:#202329}
QPushButton, QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget,
QPushButton#windowButton, QPushButton#closeWindow {
    background:#ffffff; color:#202329; border-color:#c6cad1
}
QPushButton:hover, QPushButton#windowButton:hover, QPushButton#stage:hover,
QListWidget::item:hover, QWidget#projectActions QPushButton:hover, QTabBar::tab:hover,
QComboBox::drop-down:hover, QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {
    background:#e8ebef; color:#202329
}
QPushButton#closeWindow:hover {background:#b83a3a; color:white}
QPushButton:disabled, QCheckBox:disabled {color:#747a83; background:#edeff2; border-color:#d8dce2}
QPushButton#stage:checked, QListWidget::item:selected, QWidget#review {
    color:#693b00; background:#ffedcc
}
QTabBar::tab:selected {color:#693b00; border-bottom-color:#a65d00}
QComboBox QAbstractItemView {background:white; color:#202329; selection-background-color:#ffedcc;
    selection-color:#693b00}
QCheckBox::indicator:unchecked {background:white; border-color:#737b86}
QScrollBar, QProgressBar {background:#dfe2e7; color:#202329}
QProgressBar::chunk {background:#ffca73}
QScrollBar::handle {background:#939aa5}
QScrollBar::handle:hover {background:#a65d00}
QPushButton:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QListWidget:focus {border-color:#a65d00}
QGraphicsView {background:#000000}
"""


ORANGE = "#ff7744"
UBUNTU = STYLE
for original, replacement in {
    "#1c1d20": "#28232b", "#141518": "#27142b", "#343539": "#514052",
    "#242529": "#352a39", "#303135": "#433748", "#494a50": "#67556c",
    "#17181b": "#201c23", "#101113": "#1d1920", "#222629": "#241f27",
    "#1e1f23": "#302535", "#38393e": "#58445b", "#303136": "#503854",
    "#414247": "#58465d", "#292a2e": "#47324e", "#515256": "#67516c",
    "#ffbb45": ORANGE, "#ffcf7a": "#ff966f", "#ffbd48": "#ff9063",
    "#ffbf54": "#ffa57e", "#40321e": "#542a39", "#49391e": "#71324a",
    "#895b12": "#a33916", "#201709": "#24141a", "#b7b8bf": "#d4c5d7",
    "#969ca1": "#afa2b4", "#252629": "#332c36", "#343739": "#483e4b",
}.items():
    UBUNTU = UBUNTU.replace(original, replacement)
UBUNTU += """
QWidget {selection-background-color:#923e27; selection-color:white}
QPushButton#primary:pressed:enabled {background:#f26834}
QPushButton#stage:checked:enabled {border-left:3px solid #ff7744}
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {color:#afa2b4}
QToolTip {background:#39273f; color:white; border:1px solid #b792b9; padding:5px}
"""
STYLE_LOGO = "QLabel#logoPlate {background:#ffffff; border:1px solid #ada4b0; border-radius:8px}"


def accent(widget):
    return ORANGE if widget and widget.window().property("theme") == "ubuntu" else ACCENT


def slider_colors(widget):
    """Track, filled segment and thumb outline."""
    light = widget.window().property("light")
    if not widget.isEnabled():
        return ("#cbd0d8", "#848a95", "#f2f3f5") if light else ("#49454f", "#928b9b", "#29262e")
    if light:
        return "#abb3bf", "#a65d00", "#ffffff"
    if widget.window().property("theme") == "ubuntu":
        return "#79617f", ORANGE, "#281a2c"
    return "#646872", ACCENT, "#191a1e"


def chart_colors(widget):
    if widget.window().property("theme") == "ubuntu":
        return "#352a39", TEXT, "#d4c5d7", "#58465d", ORANGE
    if widget.window().property("light"):
        return "#ffffff", "#202329", "#535c68", "#d9dce1", "#985400"
    return PANEL, TEXT, MUTED, GRID, ACCENT


def app_icon():
    """Keep the viewfinder legible at taskbar and window-switcher sizes."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        tile = QPixmap(size, size)
        tile.fill(Qt.transparent)
        with QPainter(tile) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(size / 64, size / 64)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#18191c"))
            painter.drawRoundedRect(0, 0, 64, 64, 14, 14)
            painter.setPen(QPen(QColor(ACCENT), 5, Qt.SolidLine, Qt.RoundCap))
            for x, dx in ((12, 11), (52, -11)):
                for y, dy in ((12, 11), (52, -11)):
                    painter.drawLine(x, y, x + dx, y)
                    painter.drawLine(x, y, x, y + dy)
        icon.addPixmap(tile)
    return icon


def window_icon(kind, light):
    """Draw title controls at double resolution for both palettes."""
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#202329" if light else TEXT), 2.5))
        if kind == QStyle.SP_TitleBarMinButton:
            painter.drawLine(6, 16, 26, 16)
        elif kind == QStyle.SP_TitleBarMaxButton:
            painter.drawRect(6, 6, 20, 20)
        elif kind == QStyle.SP_TitleBarNormalButton:
            painter.drawRect(6, 11, 15, 15)
            painter.drawLine(11, 8, 11, 6)
            painter.drawLine(11, 6, 26, 6)
            painter.drawLine(26, 6, 26, 21)
            painter.drawLine(26, 21, 24, 21)
        else:
            painter.drawLine(7, 7, 25, 25)
            painter.drawLine(7, 25, 25, 7)
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def viewfinder(light=False, color=ACCENT):
    """The in-app mark shared by the header and launcher."""
    mark = QPixmap(96, 76)
    mark.fill(Qt.transparent)
    with QPainter(mark) as painter:
        painter.setPen(QPen(QColor(color), 3))
        for x, dx in ((4, 16), (92, -16)):
            for y, dy in ((4, 16), (72, -16)):
                painter.drawLine(x, y, x + dx, y)
                painter.drawLine(x, y, x, y + dy)
        painter.setPen(QPen(QColor("#202329" if light else TEXT), 2))
        painter.drawRect(22, 20, 32, 32)
        painter.setPen(QPen(QColor(color), 2))
        painter.drawRect(46, 34, 26, 22)
    return mark


class FrameDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if option.state & QStyle.State_Selected:
            painter.save()
            painter.setPen(QPen(QColor(accent(option.widget)), 2, Qt.SolidLine, Qt.FlatCap))
            rect = option.rect.adjusted(2, 2, -2, -2)
            for x, dx in ((rect.left(), 12), (rect.right(), -12)):
                for y, dy in ((rect.top(), 12), (rect.bottom(), -12)):
                    painter.drawLine(x, y, x + dx, y)
                    painter.drawLine(x, y, x, y + dy)
            painter.restore()

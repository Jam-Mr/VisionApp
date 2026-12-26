"""Show live reasons on disabled widgets without replacing ordinary help."""
from weakref import ref

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QLabel, QToolTip, QWidget

from app.gui.i18n import tr


def explain(widget, *reasons):
    """Register source templates or existing localized validation labels."""
    app = QApplication.instance()
    if not hasattr(app, "disabled_help"):
        app.disabled_help = DisabledHelp(app)
        app.installEventFilter(app.disabled_help)
    widget.disabled_reasons = tuple(reason for reason in reasons if reason)


def reason_for(widget):
    messages = []
    while widget is not None and not widget.isEnabled():
        if widget.testAttribute(Qt.WA_ForceDisabled):
            for reason in getattr(widget, "disabled_reasons", ()):
                text = reason.text() if isinstance(reason, QLabel) else tr(widget, reason)
                if text and text not in messages:
                    messages.append(text)
        widget = widget.parentWidget()
    return " ".join(messages)


class DisabledHelp(QObject):
    active = None

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.EnabledChange and self.active and self.active() is watched:
            QToolTip.hideText()
            self.active = None
        if kind == QEvent.ToolTip and isinstance(watched, QWidget):
            # Qt can deliver help to the enabled container or a child viewport.
            target = watched.childAt(event.pos()) or watched
            message = reason_for(target)
            if message:
                self.active = ref(target)
                QToolTip.showText(event.globalPos(), message, target, target.rect())
                event.accept()
                return True
        return False

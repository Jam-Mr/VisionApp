"""Keep the in-app title bar while supporting native window placement."""

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow


WM_NCCALCSIZE = 0x0083


class BrandLabel(QLabel):
    """Leave the logo and controls visible when a Snap column is narrow."""

    def minimumSizeHint(self):
        return QSize(0, self.sizeHint().height())

    def paintEvent(self, event):
        if self.width() >= self.sizeHint().width():
            super().paintEvent(event)


class CustomTitleWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # Windows Snap needs a native, resizable top-level window.
        if QApplication.platformName() != "windows":
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)

    def set_initial_size(self, size):
        if QApplication.platformName() == "windows":
            # Create the frame first so Qt measures our custom caption margins.
            self.winId()
            rect = QRect(QPoint(), size)
            rect.moveCenter(self.screen().availableGeometry().center())
            self.setGeometry(rect)
        else:
            self.resize(size)

    def restore_geometry(self):
        saved = self.normalGeometry()
        self.showNormal()
        # Windows updates frame margins synchronously on restore. The maximized
        # margins would subtract the top border on every cycle.
        return self.geometry() if QApplication.platformName() == "windows" else saved

    def nativeEvent(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_NCCALCSIZE and msg.wParam:
                # The first RECT of NCCALCSIZE_PARAMS is the proposed window.
                # Keep the system resize borders and reclaim the caption for Qt.
                rect = wintypes.RECT.from_address(msg.lParam)
                left, top = rect.left, rect.top
                hwnd = wintypes.HWND(msg.hWnd)
                user32 = ctypes.windll.user32
                user32.DefWindowProcW(hwnd, msg.message, wintypes.WPARAM(msg.wParam),
                                      wintypes.LPARAM(msg.lParam))
                # Maximized frames extend beyond the work area on all four sides.
                rect.top = top + (rect.left - left if user32.IsZoomed(hwnd) else 0)
                return True, 0
        return super().nativeEvent(event_type, message)

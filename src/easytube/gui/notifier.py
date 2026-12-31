"""Notificaciones del sistema.

- Windows (y macOS): QSystemTrayIcon.showMessage, que crea la notificación nativa.
- Linux: notify-send (libnotify) si existe, porque en algunos escritorios
  (por ejemplo GNOME) no hay bandeja del sistema. Si no está, se usa la bandeja.
"""

from __future__ import annotations

import shutil
import sys

from PySide6.QtCore import QObject
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMainWindow, QSystemTrayIcon

from easytube import APP_NAME
from easytube.gui.icon import icon_file
from easytube.gui.process import start_detached


class Notifier(QObject):
    def __init__(self, window: QMainWindow, icon: QIcon):
        super().__init__(window)
        self._window = window
        self._icon = icon
        self._notify_send = shutil.which("notify-send") if sys.platform.startswith("linux") else None
        self.tray: QSystemTrayIcon | None = None

        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(icon, window)
            self.tray.setToolTip(APP_NAME)
            self.tray.activated.connect(self._on_tray_activated)
            self.tray.messageClicked.connect(self.raise_window)
            self.tray.show()

    @property
    def available(self) -> bool:
        return bool(self._notify_send) or bool(self.tray and QSystemTrayIcon.supportsMessages())

    def notify(self, title: str, body: str, error: bool = False) -> None:
        if self._notify_send:
            args = ["--app-name", APP_NAME, "--icon", icon_file(), title, body]
            if error:
                args[:0] = ["--urgency", "critical"]
            start_detached(self._notify_send, args)
        elif self.tray and QSystemTrayIcon.supportsMessages():
            kind = (QSystemTrayIcon.MessageIcon.Warning if error
                    else QSystemTrayIcon.MessageIcon.Information)
            self.tray.showMessage(title, body, kind, 6000)

    def raise_window(self) -> None:
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.raise_window()

    def hide(self) -> None:
        if self.tray:
            self.tray.hide()

"""Ejecuta el Downloader en un hilo aparte y avisa a la interfaz con señales.

Las señales de Qt emitidas desde otro hilo se entregan en el hilo de la
interfaz de forma segura, así que los callbacks de yt-dlp solo emiten señales.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QThread, Signal, Slot

from easytube.core.config import Settings
from easytube.core.downloader import Downloader, DownloadResult, Progress
from easytube.core.options import Mode


class DownloadWorker(QObject):
    progress = Signal(object)  # Progress
    log = Signal(str, str)  # nivel, mensaje
    finished = Signal(object)  # DownloadResult

    def __init__(self, url: str, settings: Settings, mode: Mode, *,
                 playlist_items: str = "", archive: str | None = None):
        super().__init__()
        self._url = url
        self._downloader = Downloader(
            settings, mode,
            on_progress=self.progress.emit,
            on_log=self.log.emit,
            playlist_items=playlist_items,
            archive=archive,
        )

    @Slot()
    def run(self) -> None:
        result: DownloadResult = self._downloader.run(self._url)
        self.finished.emit(result)

    def cancel(self) -> None:
        self._downloader.cancel()


def start_worker(worker: DownloadWorker, parent: QObject) -> QThread:
    """Mueve el worker a un QThread nuevo, lo arranca y limpia todo al terminar."""
    thread = QThread(parent)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.finished.connect(thread.quit)
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread.start()
    return thread


__all__ = ["DownloadWorker", "Progress", "start_worker"]

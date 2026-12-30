"""Historial de descargas: buscar, abrir la carpeta y volver a descargar."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from easytube.core import sync
from easytube.core.history import HistoryEntry, clear_history, load_history
from easytube.core.options import Mode
from easytube.gui import theme
from easytube.gui.sizing import available_screen_size, fit_size


def _pretty_date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return iso


def _mode_label(value: str) -> str:
    try:
        return Mode(value).label
    except ValueError:
        return value


class HistoryDialog(QDialog):
    redownloadRequested = Signal(str, str)  # url, modo

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Historial de descargas")
        self._entries: list[HistoryEntry] = []

        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar por título o enlace…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._apply_filter)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Fecha", "Título", "Tipo", "Estado"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.doubleClicked.connect(lambda _: self.open_folder())

        self.empty = QLabel("Todavía no hay descargas en el historial.")
        self.empty.setObjectName("emptyState")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.open_btn = QPushButton("Abrir carpeta")
        self.redownload_btn = QPushButton("Volver a descargar")
        self.copy_btn = QPushButton("Copiar enlace")
        self.open_btn.clicked.connect(self.open_folder)
        self.redownload_btn.clicked.connect(self.redownload)
        self.copy_btn.clicked.connect(self.copy_link)
        clear_btn = QPushButton("Borrar historial")
        clear_btn.setObjectName("ghost")
        clear_btn.clicked.connect(self.clear)
        forget_btn = QPushButton("Reiniciar sincronización")
        forget_btn.setObjectName("ghost")
        forget_btn.setToolTip("Olvida qué elementos de cada playlist ya se descargaron: la próxima "
                              "vez se bajará todo de nuevo.")
        forget_btn.clicked.connect(self.forget_sync)
        close_btn = QPushButton("Cerrar")
        close_btn.clicked.connect(self.accept)

        actions = QHBoxLayout()
        for b in (self.open_btn, self.redownload_btn, self.copy_btn):
            actions.addWidget(b)
        actions.addStretch(1)
        actions.addWidget(clear_btn)
        actions.addWidget(forget_btn)
        actions.addWidget(close_btn)

        self.count = QLabel()
        self.count.setObjectName("muted")

        layout = QVBoxLayout(self)
        layout.addWidget(self.search)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.empty, 1)
        layout.addWidget(self.count)
        layout.addLayout(actions)

        self.resize(*fit_size(860, 560, available_screen_size(self), max_h=0.85))
        self.reload()

    # ------------------------------------------------------------ datos
    def reload(self) -> None:
        self._entries = load_history()
        self.table.setRowCount(len(self._entries))
        for row, e in enumerate(self._entries):
            ok = e.status == "done"
            cells = [_pretty_date(e.date), e.title, _mode_label(e.mode),
                     "✔ Completado" if ok else "✖ Error"]
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, row)
                if col == 1:
                    item.setToolTip(f"{e.title}\n{e.url}" + (f"\n{e.message}" if e.message else ""))
                if col == 3:
                    item.setForeground(QColor(theme.OK if ok else theme.ERROR))
                self.table.setItem(row, col, item)
        has = bool(self._entries)
        self.table.setVisible(has)
        self.empty.setVisible(not has)
        self._apply_filter(self.search.text())

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().lower()
        shown = 0
        for row, e in enumerate(self._entries):
            hide = bool(needle) and needle not in e.title.lower() and needle not in e.url.lower()
            self.table.setRowHidden(row, hide)
            shown += not hide
        total = len(self._entries)
        self.count.setText(f"{shown} de {total} descargas" if needle else f"{total} descargas")
        self._update_buttons()

    def _selected(self) -> HistoryEntry | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        return self._entries[rows[0].row()]

    def _update_buttons(self) -> None:
        e = self._selected()
        self.open_btn.setEnabled(bool(e and e.folder and Path(e.folder).exists()))
        self.redownload_btn.setEnabled(e is not None)
        self.copy_btn.setEnabled(e is not None)

    # ------------------------------------------------------------ acciones
    def open_folder(self) -> None:
        e = self._selected()
        if e and e.folder and Path(e.folder).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(e.folder))

    def redownload(self) -> None:
        e = self._selected()
        if e:
            self.redownloadRequested.emit(e.url, e.mode)

    def copy_link(self) -> None:
        e = self._selected()
        if e:
            QGuiApplication.clipboard().setText(e.url)

    def clear(self) -> None:
        if QMessageBox.question(self, "Borrar historial",
                                "¿Borrar todo el historial? Los archivos descargados no se tocan."
                                ) == QMessageBox.StandardButton.Yes:
            clear_history()
            self.reload()

    def forget_sync(self) -> None:
        if QMessageBox.question(
                self, "Reiniciar sincronización",
                "EasyTube olvidará qué elementos de cada playlist ya descargaste, y la próxima "
                "vez que descargues una playlist con «Solo lo nuevo» se bajará completa.\n\n"
                "¿Continuar?") == QMessageBox.StandardButton.Yes:
            n = sync.forget_all()
            QMessageBox.information(self, "Sincronización", f"Se reinició el registro de {n} playlist(s).")

"""Diálogo para elegir qué elementos de una playlist o álbum descargar."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QVBoxLayout, QWidget,
)

from easytube.core.info import PlaylistEntry, format_duration
from easytube.gui.sizing import available_screen_size, fit_size


class SelectionDialog(QDialog):
    def __init__(self, title: str, entries: list[PlaylistEntry], selected: set[int] | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Elegir elementos")
        self._entries = entries

        header = QLabel(f"<b>{title}</b>")
        header.setWordWrap(True)
        hint = QLabel("Marca lo que quieres descargar. El número de pista se conserva.")
        hint.setObjectName("muted")

        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Buscar en la lista…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)

        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        width = len(str(len(entries)))
        for e in entries:
            dur = format_duration(e.duration)
            text = f"{e.index:0{width}d}  ·  {e.title}" + (f"   —  {dur}" if dur else "")
            item = QListWidgetItem(text)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            checked = selected is None or e.index in selected
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, e.index)
            self.list.addItem(item)
        self.list.itemChanged.connect(self._update_count)

        all_btn = QPushButton("Marcar todos")
        none_btn = QPushButton("Desmarcar todos")
        all_btn.clicked.connect(lambda: self._set_all(True))
        none_btn.clicked.connect(lambda: self._set_all(False))
        self.count = QLabel()
        self.count.setObjectName("muted")
        tools = QHBoxLayout()
        tools.addWidget(all_btn)
        tools.addWidget(none_btn)
        tools.addStretch(1)
        tools.addWidget(self.count)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Usar selección")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(header)
        layout.addWidget(hint)
        layout.addWidget(self.filter)
        layout.addWidget(self.list, 1)
        layout.addLayout(tools)
        layout.addWidget(self.buttons)

        self.resize(*fit_size(620, 640, available_screen_size(self), max_h=0.85))
        self._update_count()

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().lower()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _set_all(self, checked: bool) -> None:
        """Marca o desmarca lo visible (si hay un filtro, solo lo filtrado)."""
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.list.blockSignals(True)
        for i in range(self.list.count()):
            item = self.list.item(i)
            if not item.isHidden():
                item.setCheckState(state)
        self.list.blockSignals(False)
        self._update_count()

    def _update_count(self, *_args) -> None:
        n = len(self.selected_indexes())
        self.count.setText(f"{n} de {len(self._entries)} seleccionados")
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(n > 0)

    def selected_indexes(self) -> list[int]:
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.CheckState.Checked]

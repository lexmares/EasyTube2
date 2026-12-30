"""Widgets propios: miniatura redondeada, etiqueta recortada, selector de modo,
tarjeta de vista previa y elemento de la cola."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from easytube.core.downloader import Progress
from easytube.core.info import MediaInfo
from easytube.core.options import Mode
from easytube.core.queue import ItemStatus, QueueItem
from easytube.gui import theme

_MODE_GLYPH = {Mode.SONG: "♪", Mode.PLAYLIST: "≡", Mode.VIDEO: "▶", Mode.VIDEO_PLAYLIST: "▤"}


def human_bytes(n: float | None) -> str:
    if not n:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def human_eta(seconds: int | None) -> str:
    if seconds is None:
        return ""
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d} restantes"


# ---------------------------------------------------------------- básicos
class ThumbnailLabel(QLabel):
    """Imagen recortada al centro (como object-fit: cover) con esquinas redondeadas."""

    def __init__(self, width: int, height: int, radius: int = 10):
        super().__init__()
        self._size = QSize(width, height)
        self._radius = radius
        self._glyph = "▶"
        self._data: bytes | None = None
        self.setFixedSize(self._size)
        self.set_image(None)

    def set_box(self, width: int, height: int) -> None:
        """Cambia el tamaño del recuadro (rectangular o cuadrado) y redibuja."""
        if (width, height) == (self._size.width(), self._size.height()):
            return
        self._size = QSize(width, height)
        self.setFixedSize(self._size)
        self.set_image(self._data)

    def set_glyph(self, glyph: str) -> None:
        self._glyph = glyph

    def set_image(self, data: bytes | None) -> None:
        self._data = data
        source = QPixmap()
        if data:
            source.loadFromData(data)
        self.setPixmap(self._render(source if not source.isNull() else None))

    def _render(self, source: QPixmap | None) -> QPixmap:
        ratio = self.devicePixelRatioF()
        w, h = self._size.width(), self._size.height()
        out = QPixmap(int(w * ratio), int(h * ratio))
        out.setDevicePixelRatio(ratio)
        out.fill(Qt.GlobalColor.transparent)

        painter = QPainter(out)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), self._radius, self._radius)
        painter.setClipPath(path)

        if source is None:
            painter.fillRect(0, 0, w, h, QColor(theme.SURFACE_2))
            painter.setPen(QColor(theme.MUTED))
            font = QFont(self.font())
            font.setPointSizeF(max(10.0, h / 3.2))
            painter.setFont(font)
            painter.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, self._glyph)
        else:
            scaled = source.scaled(int(w * ratio), int(h * ratio),
                                   Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
            scaled.setDevicePixelRatio(ratio)
            x = (scaled.width() / ratio - w) / 2
            y = (scaled.height() / ratio - h) / 2
            painter.drawPixmap(QRectF(-x, -y, scaled.width() / ratio, scaled.height() / ratio),
                               scaled, QRectF(scaled.rect()))
        painter.end()
        return out


class ElidedLabel(QLabel):
    """Una sola línea que se recorta con «…» si no cabe; el texto completo va en el tooltip."""

    def __init__(self, text: str = ""):
        super().__init__()
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(40)
        self.set_full_text(text)

    def set_full_text(self, text: str) -> None:
        self._full = text
        self.setToolTip(text)
        self._update()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update()

    def _update(self) -> None:
        metrics = self.fontMetrics()
        self.setText(metrics.elidedText(self._full, Qt.TextElideMode.ElideRight,
                                        max(self.width(), 40)))


class SegmentedControl(QWidget):
    modeChanged = Signal(object)  # Mode

    def __init__(self):
        super().__init__()
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        modes = list(Mode)
        for i, mode in enumerate(modes):
            btn = QPushButton(f"{_MODE_GLYPH[mode]}  {mode.label}")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("segment", "left" if i == 0 else "right" if i == len(modes) - 1 else "mid")
            btn.setProperty("mode", mode.value)
            self._group.addButton(btn, i)
            layout.addWidget(btn)
        self._group.button(0).setChecked(True)
        self._group.idToggled.connect(self._on_toggled)

    def _on_toggled(self, _id: int, checked: bool) -> None:
        if checked:
            self.modeChanged.emit(self.mode())

    def mode(self) -> Mode:
        return Mode(self._group.checkedButton().property("mode"))

    def set_mode(self, mode: Mode) -> None:
        for btn in self._group.buttons():
            if btn.property("mode") == mode.value:
                btn.setChecked(True)


def _badge(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("badge")
    label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return label


def _ghost(text: str, tooltip: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setObjectName("ghost")
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        btn.setToolTip(tooltip)
    return btn


def _repolish(widget: QWidget) -> None:
    """Vuelve a aplicar el QSS después de cambiar una propiedad dinámica."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


# ---------------------------------------------------------------- vista previa
class PreviewCard(QFrame):
    addRequested = Signal()
    chooseRequested = Signal()  # "Elegir elementos…" (playlists)

    def __init__(self):
        super().__init__()
        self.setObjectName("card")

        self.thumb = ThumbnailLabel(192, 108, radius=10)
        self.title = QLabel()
        self.title.setObjectName("previewTitle")
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.subtitle = QLabel()
        self.subtitle.setObjectName("muted")
        self.subtitle.setWordWrap(True)
        self.kind = _badge("")

        self.add_btn = QPushButton("＋  Agregar a la cola")
        self.add_btn.setObjectName("primary")
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self.addRequested)

        text_col = QVBoxLayout()
        text_col.setSpacing(6)
        text_col.addWidget(self.kind, alignment=Qt.AlignmentFlag.AlignLeft)
        text_col.addWidget(self.title)
        text_col.addWidget(self.subtitle)
        text_col.addStretch(1)
        # Playlists: elegir qué elementos bajar
        self.choose_btn = QPushButton("☰  Elegir elementos…")
        self.choose_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.choose_btn.clicked.connect(self.chooseRequested)
        self.selection_label = QLabel()
        self.selection_label.setObjectName("muted")
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.add_btn)
        buttons.addWidget(self.choose_btn)
        buttons.addWidget(self.selection_label)
        buttons.addStretch(1)
        text_col.addLayout(buttons)
        self.set_choose_available(False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(16)
        layout.addWidget(self.thumb, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(text_col, 1)

    def set_square(self, square: bool) -> None:
        """Música: portada cuadrada (como quedará en el archivo); video: 16:9."""
        if square:
            self.thumb.set_box(108, 108)
        else:
            self.thumb.set_box(192, 108)

    def set_choose_available(self, available: bool, selection_text: str = "") -> None:
        self.choose_btn.setVisible(available)
        self.selection_label.setVisible(available and bool(selection_text))
        self.selection_label.setText(selection_text)

    def show_loading(self) -> None:
        self.thumb.set_glyph("…")
        self.thumb.set_image(None)
        self.kind.setText("Buscando…")
        self.title.setText("Obteniendo información del enlace")
        self.subtitle.setText("Puedes agregarlo a la cola sin esperar.")
        self.set_choose_available(False)
        self.add_btn.setEnabled(True)
        self.show()

    def show_error(self, message: str) -> None:
        self.thumb.set_glyph("!")
        self.thumb.set_image(None)
        self.kind.setText("Sin vista previa")
        self.title.setText(message)
        self.subtitle.setText("Aun así puedes intentar descargarlo.")
        self.set_choose_available(False)
        self.add_btn.setEnabled(True)
        self.show()

    def show_info(self, info: MediaInfo, thumbnail: bytes | None) -> None:
        self.thumb.set_glyph("≡" if info.is_playlist else "▶")
        self.thumb.set_image(thumbnail)
        self.kind.setText("Playlist / álbum" if info.is_playlist else "Video / canción")
        self.title.setText(info.title)
        self.subtitle.setText(info.subtitle)
        self.add_btn.setEnabled(True)
        self.show()


# ---------------------------------------------------------------- cola
class QueueItemWidget(QFrame):
    cancelRequested = Signal(int)
    removeRequested = Signal(int)
    retryRequested = Signal(int)
    openRequested = Signal(int)

    def __init__(self, item: QueueItem, square_thumb: bool = False):
        super().__init__()
        self.item_id = item.id
        self.setObjectName("queueItem")

        self.thumb = ThumbnailLabel(63, 63, radius=8) if square_thumb else ThumbnailLabel(112, 63, radius=8)
        self.thumb.set_glyph(_MODE_GLYPH[item.mode])
        self.title = ElidedLabel()
        self.title.setObjectName("itemTitle")
        self.mode_badge = _badge(item.mode.label)
        self.subtitle = ElidedLabel()
        self.subtitle.setObjectName("muted")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 100)
        self.status = ElidedLabel()

        meta = QHBoxLayout()
        meta.setSpacing(8)
        meta.addWidget(self.mode_badge)
        meta.addWidget(self.subtitle, 1)

        text_col = QVBoxLayout()
        text_col.setSpacing(5)
        text_col.addWidget(self.title)
        text_col.addLayout(meta)
        text_col.addWidget(self.progress)
        text_col.addWidget(self.status)

        self.cancel_btn = _ghost("Cancelar")
        self.retry_btn = _ghost("↻  Reintentar")
        self.open_btn = _ghost("Abrir carpeta")
        self.remove_btn = _ghost("✕", "Quitar de la cola")
        self.cancel_btn.clicked.connect(lambda: self.cancelRequested.emit(self.item_id))
        self.retry_btn.clicked.connect(lambda: self.retryRequested.emit(self.item_id))
        self.open_btn.clicked.connect(lambda: self.openRequested.emit(self.item_id))
        self.remove_btn.clicked.connect(lambda: self.removeRequested.emit(self.item_id))

        actions = QHBoxLayout()
        actions.setSpacing(2)
        for btn in (self.open_btn, self.retry_btn, self.cancel_btn, self.remove_btn):
            actions.addWidget(btn)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)
        layout.addWidget(self.thumb)
        layout.addLayout(text_col, 1)
        layout.addLayout(actions)

        self.update_from(item)

    def update_from(self, item: QueueItem) -> None:
        self.title.set_full_text(item.title)
        self.subtitle.set_full_text(item.subtitle)
        if item.thumbnail:
            self.thumb.set_image(item.thumbnail)

        st = item.status
        active = st is ItemStatus.DOWNLOADING
        self.setProperty("active", "true" if active else "false")
        _repolish(self)

        self.progress.setVisible(active or st is ItemStatus.DONE)
        if st is ItemStatus.DONE:
            self.progress.setRange(0, 100)
            self.progress.setValue(100)
        elif st is ItemStatus.PENDING:
            self.progress.setValue(0)

        kind = {ItemStatus.DONE: "ok", ItemStatus.ERROR: "error",
                ItemStatus.CANCELLED: "warning"}.get(st, "info")
        text = item.message or st.label
        if st is ItemStatus.DOWNLOADING and not item.message:
            text = "Iniciando…"
        self.set_status(text, kind)

        self.cancel_btn.setVisible(active)
        self.retry_btn.setVisible(st in (ItemStatus.ERROR, ItemStatus.CANCELLED))
        self.open_btn.setVisible(st is ItemStatus.DONE and bool(item.files))
        self.remove_btn.setVisible(not active)

    def set_status(self, text: str, kind: str = "info") -> None:
        self.status.setStyleSheet(f"color: {theme.STATUS_COLORS.get(kind, theme.MUTED)};")
        self.status.set_full_text(text)

    def set_progress(self, p: Progress) -> None:
        prefix = f"{p.item_index} de {p.item_count}  ·  " if p.item_index and p.item_count else ""
        if p.stage == "downloading":
            if p.percent is None:
                self.progress.setRange(0, 0)
            else:
                self.progress.setRange(0, 100)
                self.progress.setValue(int(p.percent))
            parts = [f"{human_bytes(p.downloaded_bytes)} de {human_bytes(p.total_bytes)}"]
            if p.speed:
                parts.append(f"{human_bytes(p.speed)}/s")
            if p.eta is not None:
                parts.append(human_eta(p.eta))
            self.set_status(prefix + "  ·  ".join(parts))
        elif p.stage == "processing":
            self.progress.setRange(0, 100)
            self.progress.setValue(100)
            self.set_status(prefix + PP_LABELS.get(p.postprocessor, "Procesando") + "…")
        elif p.stage == "finished_item":
            self.set_status(prefix + "Archivo listo", "info")


PP_LABELS = {
    "FFmpegExtractAudio": "Convirtiendo audio",
    "FFmpegMerger": "Uniendo audio y video",
    "FFmpegVideoRemuxer": "Cambiando contenedor",
    "FFmpegMetadata": "Agregando metadatos",
    "EmbedThumbnail": "Incrustando portada",
    "SquareCover": "Recortando portada",
    "NormalizeAudio": "Normalizando volumen",
    "SponsorBlock": "Consultando SponsorBlock",
    "ModifyChapters": "Quitando segmentos (SponsorBlock)",
    "MoveFiles": "Guardando archivo",
}


# ---------------------------------------------------------------- barras de aviso
class InfoBar(QFrame):
    """Barra delgada con un mensaje, botones de acción y una ✕ para cerrarla.
    Se usa para: actualización de yt-dlp, enlace copiado y avisos varios."""

    def __init__(self):
        super().__init__()
        self.setObjectName("infoBar")
        self.label = QLabel()
        self.label.setWordWrap(True)
        self._actions = QHBoxLayout()
        self._actions.setSpacing(6)
        close = _ghost("✕", "Cerrar")
        close.clicked.connect(self.hide)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 6, 6)
        layout.setSpacing(10)
        layout.addWidget(self.label, 1)
        layout.addLayout(self._actions)
        layout.addWidget(close)
        self.hide()

    def show_message(self, text: str, actions=(), kind: str = "info") -> None:
        """actions: lista de (texto del botón, función)."""
        while self._actions.count():
            widget = self._actions.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        for label, callback in actions:
            btn = QPushButton(label)
            btn.setObjectName("primary")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(callback)
            self._actions.addWidget(btn)
        self.setProperty("kind", kind)
        _repolish(self)
        self.label.setText(text)
        self.show()


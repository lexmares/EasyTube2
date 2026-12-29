"""Ícono de EasyTube dibujado con QPainter (no depende de archivos de imagen)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from easytube.core.config import data_dir

_SIZES = (16, 24, 32, 48, 64, 128, 256)


def render_icon(size: int = 256) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 256  # todo se diseña sobre 256×256 y se escala

    # Fondo: cuadrado redondeado con degradado morado
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor("#8f82ff"))
    grad.setColorAt(1, QColor("#5b47e0"))
    bg = QPainterPath()
    bg.addRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 56 * s, 56 * s)
    p.fillPath(bg, QBrush(grad))

    # Flecha de descarga
    pen = QPen(QColor("white"), 26 * s, Qt.PenStyle.SolidLine,
               Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawLine(QPointF(128 * s, 58 * s), QPointF(128 * s, 150 * s))
    arrow = QPainterPath(QPointF(82 * s, 112 * s))
    arrow.lineTo(128 * s, 158 * s)
    arrow.lineTo(174 * s, 112 * s)
    p.drawPath(arrow)
    # Bandeja
    p.drawLine(QPointF(70 * s, 196 * s), QPointF(186 * s, 196 * s))
    p.end()
    return pix


def app_icon() -> QIcon:
    icon = QIcon()
    for size in _SIZES:
        icon.addPixmap(render_icon(size))
    return icon


def icon_file() -> str:
    """Guarda el ícono como PNG (lo usa notify-send en Linux) y devuelve la ruta."""
    path: Path = data_dir() / "easytube.png"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        render_icon(256).save(str(path), "PNG")
    return str(path)

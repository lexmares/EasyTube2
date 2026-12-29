"""Tamaño de ventanas según la pantalla (laptops pequeñas, monitores grandes)."""

from __future__ import annotations


def available_screen_size(widget) -> tuple[int, int] | None:
    """Ancho y alto útiles de la pantalla donde está el widget (sin barras del sistema)."""
    from PySide6.QtGui import QGuiApplication
    screen = widget.screen() or QGuiApplication.primaryScreen()
    if screen is None:
        return None
    geo = screen.availableGeometry()
    return geo.width(), geo.height()


def fit_size(wanted_w: int, wanted_h: int, available: tuple[int, int] | None,
             max_w: float = 0.95, max_h: float = 0.9) -> tuple[int, int]:
    """El tamaño deseado, recortado para que quepa en la pantalla (por ejemplo, 90 % del alto)."""
    if available is None:
        return wanted_w, wanted_h
    avail_w, avail_h = available
    return min(wanted_w, int(avail_w * max_w)), min(wanted_h, int(avail_h * max_h))

"""Herramientas incluidas dentro del ejecutable (FFmpeg, ffprobe y Deno).

Cuando EasyTube corre empaquetado con PyInstaller, el build copia esos
programas a la carpeta interna `bin/`. Al iniciar, esa carpeta se pone al
principio del PATH: así yt-dlp, la revisión del sistema y todo lo demás los
encuentran sin configurar nada, y tienen prioridad sobre versiones del sistema.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundled_bin_dir() -> Path | None:
    if not is_frozen():
        return None
    base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    folder = base / "bin"
    return folder if folder.is_dir() else None


def _prepend_env(var: str, folder: Path) -> None:
    current = os.environ.get(var, "")
    if str(folder) not in current.split(os.pathsep):
        os.environ[var] = str(folder) + (os.pathsep + current if current else "")


def add_bundled_tools_to_path() -> Path | None:
    folder = bundled_bin_dir()
    if folder is not None:
        _prepend_env("PATH", folder)
        if sys.platform.startswith("linux"):
            # ffmpeg/ffprobe usan bibliotecas compartidas (libavcodec.so.N…) que
            # vienen en la misma carpeta. En Windows no hace falta: las DLL junto
            # al .exe se encuentran solas.
            _prepend_env("LD_LIBRARY_PATH", folder)
    return folder

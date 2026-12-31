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


def clean_child_environment(env: dict[str, str]) -> dict[str, str]:
    """Entorno para lanzar un programa que debe ser independiente de esta app
    (reiniciar tras actualizar, abrir el instalador, notify-send…).

    PyInstaller modifica el entorno de la app (variables internas, rutas de
    bibliotecas) y los programas lanzados lo heredan. Si la app nueva hereda las
    rutas del AppImage viejo, que desaparecen al cerrarlo, no encuentra su propio
    FFmpeg ni Deno. Aquí se deshacen esos cambios.
    """
    clean = {k: v for k, v in env.items()
             if not k.startswith("_PYI_") and k not in ("_MEIPASS2", "LD_LIBRARY_PATH_ORIG")}
    # Forma oficial de PyInstaller de lanzar una instancia nueva e independiente
    clean["PYINSTALLER_RESET_ENVIRONMENT"] = "1"

    # Bibliotecas: volver a las del sistema (PyInstaller guarda el valor original)
    original = env.get("LD_LIBRARY_PATH_ORIG")
    if original:
        clean["LD_LIBRARY_PATH"] = original
    else:
        clean.pop("LD_LIBRARY_PATH", None)

    # PATH: quitar la carpeta de herramientas incluidas (de esta y de versiones previas)
    bundled = bundled_bin_dir()
    parts = [p for p in env.get("PATH", "").split(os.pathsep)
             if p and p != str(bundled) and not p.replace("\\", "/").endswith("/_internal/bin")]
    clean["PATH"] = os.pathsep.join(parts)
    return clean

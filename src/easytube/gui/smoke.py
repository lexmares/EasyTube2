"""Prueba rápida del ejecutable empaquetado (la usa packaging/build.py).

Se activa con EASYTUBE_SMOKE_TEST=<archivo>. No abre ventanas ni toca la
configuración de la usuaria: importa todo lo necesario, revisa que FFmpeg y
Deno vengan incluidos y escribe el resultado en el archivo indicado
(un ejecutable sin consola de Windows no tiene salida estándar).
"""

from __future__ import annotations

import sys
import traceback


def run(report_path: str) -> int:
    lines, ok = [], True
    try:
        from PySide6.QtWidgets import QApplication

        import mutagen  # noqa: F401
        import yt_dlp
        import yt_dlp_ejs  # noqa: F401

        from easytube import __version__
        from easytube.core.bundled import bundled_bin_dir
        from easytube.core.system_check import get_system_status
        from easytube.gui import main_window  # noqa: F401  (importa toda la interfaz)
        from easytube.gui.icon import render_icon

        app = QApplication.instance() or QApplication(sys.argv)
        lines.append(f"EasyTube {__version__} · yt-dlp {yt_dlp.version.__version__}")
        lines.append(f"bin incluido: {bundled_bin_dir()}")
        if render_icon(64).isNull():
            ok = False
            lines.append("FALLA: no se pudo dibujar el ícono")
        for tool in get_system_status().tools:
            if tool.name == "Node.js":
                continue  # opcional
            lines.append(f"{'OK   ' if tool.found else 'FALTA'} {tool.name} {tool.version} {tool.path}")
            ok &= tool.found

        # Que existan no basta: cada herramienta tiene que ejecutarse (por ejemplo,
        # ffmpeg falla al arrancar si falta una de sus bibliotecas compartidas)
        import shutil
        import subprocess
        for exe, args, expected in (("ffmpeg", ["-version"], "ffmpeg version"),
                                    ("ffprobe", ["-version"], "ffprobe version"),
                                    ("deno", ["--version"], "deno")):
            path = shutil.which(exe)
            try:
                run = subprocess.run([path, *args], capture_output=True, text=True, timeout=30)
                works = run.returncode == 0 and expected in run.stdout
                detail = (run.stdout or run.stderr).strip().splitlines()[:1]
            except Exception as exc:  # noqa: BLE001
                works, detail = False, [str(exc)]
            lines.append(f"{'EJECUTA' if works else 'FALLA  '} {exe}: {' '.join(detail)}")
            ok &= works
        # Qt debe poder leer las miniaturas (YouTube las entrega en JPEG o WebP)
        from PySide6.QtGui import QImageReader
        formats = {f.data().decode() for f in QImageReader.supportedImageFormats()}
        missing = {"jpeg", "png", "webp"} - formats
        lines.append(f"{'OK   ' if not missing else 'FALTA'} formatos de imagen: "
                     + (", ".join(sorted(missing)) if missing else "jpeg, png, webp"))
        ok &= not missing

        # Abrir y cerrar una ventana de verdad (en Linux, en una pantalla virtual)
        from PySide6.QtWidgets import QLabel
        win = QLabel("EasyTube")
        win.resize(320, 120)
        win.show()
        app.processEvents()
        lines.append(f"OK    ventana mostrada (plataforma Qt: {app.platformName()})")
        win.close()
        del app
    except Exception:
        ok = False
        lines.append(traceback.format_exc())
    lines.append("RESULTADO: " + ("correcto" if ok else "con fallas"))
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return 0 if ok else 1

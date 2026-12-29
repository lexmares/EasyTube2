"""Postprocesador propio: recorta la miniatura a cuadrado antes de incrustarla.

YouTube entrega miniaturas 16:9 (por ejemplo 1280×720). En las canciones de
YouTube Music la carátula está centrada, así que basta con recortar el centro:
de 1280×720 sale una portada de 720×720 con los píxeles originales, sin escalar.
Se guarda como JPEG de máxima calidad (-q:v 1) y color completo 4:4:4.
"""

from __future__ import annotations

import os

from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor
from yt_dlp.utils import replace_extension

# Recorte centrado del lado más corto. Las comillas protegen las comas de min().
CROP_FILTER = "crop='min(iw,ih)':'min(iw,ih)'"


class SquareCoverPP(FFmpegPostProcessor):
    def run(self, info):
        files_to_delete = []
        files_to_move = info.setdefault("__files_to_move", {})

        for thumb in info.get("thumbnails") or []:
            original = thumb.get("filepath")
            if not original or not os.path.exists(original):
                continue

            squared = replace_extension(original, "square.jpg")
            self.to_screen(f'Recortando portada a cuadrado: "{original}"')
            _, ext = os.path.splitext(original)
            input_opts = [] if ext.lower() == ".gif" else ["-f", "image2", "-pattern_type", "none"]
            self.real_run_ffmpeg(
                [(original, input_opts)],
                [(squared, ["-vf", CROP_FILTER, "-pix_fmt", "yuvj444p", "-q:v", "1", "-update", "1"])],
            )

            thumb["filepath"] = squared
            thumb.pop("width", None)
            thumb.pop("height", None)
            files_to_delete.append(original)
            if original in files_to_move:
                files_to_move[squared] = replace_extension(files_to_move.pop(original), "square.jpg")

        return files_to_delete, info

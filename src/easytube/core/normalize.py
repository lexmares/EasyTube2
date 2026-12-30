"""Postprocesador propio: normaliza el volumen de la música (loudnorm de FFmpeg).

Deja cada canción a -14 LUFS, el nivel que usan Spotify y YouTube, para que
todas suenen parejas. Va justo después de extraer el audio (y de los recortes
de SponsorBlock) y antes de los metadatos y la portada.

No se puede hacer con un simple argumento de FFmpeg en la extracción: cuando el
audio original ya viene en el formato pedido (opus -> opus), yt-dlp lo copia sin
recodificar, y un filtro de volumen no se aplica a una copia. Aquí sí se recodifica,
con calidad alta para el formato.
"""

from __future__ import annotations

import os

from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor
from yt_dlp.utils import prepend_extension

LOUDNORM = "loudnorm=I=-14:TP=-1.5:LRA=11"

# Códec y calidad de salida para cada formato
_CODECS = {
    "opus": ["-c:a", "libopus", "-b:a", "160k"],
    "mp3": ["-c:a", "libmp3lame", "-q:a", "0"],
    "m4a": ["-c:a", "aac", "-b:a", "256k"],
    "flac": ["-c:a", "flac"],
    "wav": ["-c:a", "pcm_s16le"],
}


class NormalizeAudioPP(FFmpegPostProcessor):
    def _sample_rate(self, path: str, ext: str) -> str:
        if ext == "opus":
            return "48000"  # opus solo admite ciertas frecuencias; 48 kHz es la estándar
        try:
            streams = self.get_metadata_object(path).get("streams") or []
            rate = next((s.get("sample_rate") for s in streams if s.get("codec_type") == "audio"), None)
            return str(int(rate)) if rate else "44100"
        except Exception:
            return "44100"

    def run(self, info):
        path = info.get("filepath")
        ext = (info.get("ext") or os.path.splitext(path or "")[1].lstrip(".")).lower()
        if not path or ext not in _CODECS or not os.path.exists(path):
            self.to_screen("Formato no compatible con la normalización; se omite")
            return [], info

        tmp = prepend_extension(path, "temp")
        self.to_screen(f'Normalizando volumen: "{path}"')
        # loudnorm trabaja a 192 kHz por dentro: se devuelve a la frecuencia original
        self.real_run_ffmpeg(
            [(path, [])],
            [(tmp, ["-map", "0:a", "-af", LOUDNORM, "-ar", self._sample_rate(path, ext),
                    *_CODECS[ext], "-map_metadata", "0"])],
        )
        os.replace(tmp, path)
        return [], info

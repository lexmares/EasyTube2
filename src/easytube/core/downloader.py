"""Descarga usando la API de Python de yt-dlp (sin subprocess ni consola).

Uso básico:
    dl = Downloader(settings, Mode.SONG, on_progress=print, on_log=print)
    result = dl.run("https://music.youtube.com/watch?v=...")

`run()` bloquea hasta terminar, así que la interfaz lo llama desde un hilo.
`cancel()` se puede llamar desde cualquier otro hilo.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field, replace
from typing import Callable

import yt_dlp
from yt_dlp.utils import DownloadCancelled, DownloadError

from easytube.core.config import Settings
from easytube.core.options import Mode, build_options, wants_square_cover
from easytube.core.square_cover import SquareCoverPP


@dataclass
class Progress:
    stage: str  # "downloading" | "processing" | "finished_item"
    title: str = ""
    percent: float | None = None
    downloaded_bytes: int | None = None
    total_bytes: int | None = None
    speed: float | None = None  # bytes/s
    eta: int | None = None  # segundos
    item_index: int | None = None  # posición en la playlist
    item_count: int | None = None
    postprocessor: str = ""


@dataclass
class DownloadResult:
    success: bool
    cancelled: bool = False
    message: str = ""
    files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


ProgressCallback = Callable[[Progress], None]
LogCallback = Callable[[str, str], None]  # (nivel, mensaje)


class _Logger:
    """Recibe los mensajes de yt-dlp y los reenvía a la interfaz."""

    def __init__(self, on_log: LogCallback | None, errors: list[str]):
        self._on_log = on_log
        self._errors = errors

    def _emit(self, level: str, msg: str) -> None:
        if self._on_log:
            self._on_log(level, msg)

    def debug(self, msg: str) -> None:
        # yt-dlp manda los mensajes informativos por debug sin el prefijo "[debug] "
        if not msg.startswith("[debug] "):
            self._emit("info", msg)

    def info(self, msg: str) -> None:
        self._emit("info", msg)

    def warning(self, msg: str) -> None:
        self._emit("warning", msg)

    def error(self, msg: str) -> None:
        self._errors.append(msg)
        self._emit("error", msg)


# Traducción de los errores más comunes a algo entendible
_FRIENDLY_ERRORS = [
    ("ffmpeg not found", "No se encontró FFmpeg. Instálalo o indica su ruta en Configuración."),
    ("ffprobe", "No se encontró ffprobe (viene junto con FFmpeg)."),
    ("Unsupported URL", "Ese enlace no es compatible."),
    ("is not a valid URL", "Eso no parece un enlace válido."),
    ("Video unavailable", "El video no está disponible."),
    ("Private video", "El video es privado."),
    ("Sign in to confirm your age", "El video tiene restricción de edad y requiere iniciar sesión."),
    ("Requested format is not available", "El formato pedido no está disponible para este video."),
    ("No supported JavaScript runtime", "No se encontró Deno ni Node; algunos formatos de YouTube pueden faltar."),
    ("HTTP Error 403", "YouTube rechazó la descarga (403). Actualiza yt-dlp y revisa que Deno esté instalado."),
    ("No such file", "No se encontró el archivo."),
    ("Unable to download webpage","No hay conexión o el sitio no respondió."),
]


def friendly_error(raw: str) -> str:
    low = raw.lower()
    for needle, text in _FRIENDLY_ERRORS:
        if needle.lower() in low:
            return text
    return raw.removeprefix("ERROR: ").strip()


class Downloader:
    def __init__(
        self,
        settings: Settings,
        mode: Mode,
        on_progress: ProgressCallback | None = None,
        on_log: LogCallback | None = None,
    ):
        # Copia: cambiar la configuración a media descarga no afecta esta descarga
        self.settings = replace(settings)
        self.mode = mode
        self._on_progress = on_progress
        self._on_log = on_log
        self._cancel = threading.Event()
        self._files: list[str] = []
        self._errors: list[str] = []

    # --- control -------------------------------------------------------
    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    # --- hooks de yt-dlp -----------------------------------------------
    def _check_cancel(self) -> None:
        if self._cancel.is_set():
            raise DownloadCancelled("Descarga cancelada por el usuario")

    def _emit(self, progress: Progress) -> None:
        if self._on_progress:
            self._on_progress(progress)

    def _progress_hook(self, d: dict) -> None:
        self._check_cancel()
        info = d.get("info_dict") or {}
        common = dict(
            title=info.get("title") or "",
            item_index=info.get("playlist_index") if self.mode.is_playlist else None,
            item_count=info.get("n_entries") if self.mode.is_playlist else None,
        )

        if d["status"] == "downloading":
            done = d.get("downloaded_bytes")
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            percent = (done / total * 100) if done is not None and total else None
            self._emit(Progress(
                stage="downloading", percent=percent, downloaded_bytes=done,
                total_bytes=total, speed=d.get("speed"), eta=d.get("eta"), **common,
            ))
        elif d["status"] == "finished":
            self._emit(Progress(stage="processing", percent=100.0, **common))

    def _postprocessor_hook(self, d: dict) -> None:
        info = d.get("info_dict") or {}
        if d["status"] == "started":
            self._emit(Progress(
                stage="processing", title=info.get("title") or "",
                postprocessor=d.get("postprocessor", ""),
            ))
        elif d["status"] == "finished" and d.get("postprocessor") == "MoveFiles":
            # MoveFiles es el último paso. El info_dict del hook es la copia previa
            # al movimiento, así que armamos la ruta final igual que lo hace yt-dlp.
            path = info.get("filepath")
            if path:
                final_dir = info.get("__finaldir") or os.path.dirname(path)
                self._files.append(os.path.join(final_dir, os.path.basename(path)))
            self._emit(Progress(
                stage="finished_item", title=info.get("title") or "", percent=100.0,
                item_index=info.get("playlist_index") if self.mode.is_playlist else None,
                item_count=info.get("n_entries") if self.mode.is_playlist else None,
            ))
            self._check_cancel()

    # --- descarga ------------------------------------------------------
    def build_options(self) -> dict:
        opts = build_options(self.settings, self.mode)
        opts["logger"] = _Logger(self._on_log, self._errors)
        opts["progress_hooks"] = [self._progress_hook]
        opts["postprocessor_hooks"] = [self._postprocessor_hook]
        return opts

    def run(self, url: str) -> DownloadResult:
        url = url.strip()
        if not url:
            return DownloadResult(False, message="Pega un enlace primero.")

        try:
            with yt_dlp.YoutubeDL(self.build_options()) as ydl:
                if wants_square_cover(self.settings, self.mode):
                    # "before_dl": la miniatura ya está guardada y aún no se incrusta
                    ydl.add_post_processor(SquareCoverPP(ydl), when="before_dl")
                retcode = ydl.download([url])
        except DownloadCancelled:
            return DownloadResult(False, cancelled=True, message="Descarga cancelada.",
                                  files=self._files, errors=self._errors)
        except DownloadError as exc:
            return DownloadResult(False, message=friendly_error(str(exc)),
                                  files=self._files, errors=self._errors)
        except Exception as exc:  # error inesperado: que la app no se caiga
            return DownloadResult(False, message=f"Error inesperado: {exc}",
                                  files=self._files, errors=self._errors)

        if self._errors and not self._files:
            return DownloadResult(False, message=friendly_error(self._errors[-1]),
                                  files=self._files, errors=self._errors)
        if self._errors:
            return DownloadResult(True, files=self._files, errors=self._errors,
                                  message=f"Listo: {len(self._files)} archivo(s); "
                                          f"{len(self._errors)} con error.")
        if retcode != 0:
            return DownloadResult(False, message="yt-dlp terminó con errores.",
                                  files=self._files, errors=self._errors)
        return DownloadResult(True, files=self._files,
                              message=f"Descarga completada: {len(self._files)} archivo(s).")

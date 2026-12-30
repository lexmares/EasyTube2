"""Configuración persistente de EasyTube.

Solo guarda preferencias del usuario. El estado temporal de una descarga
(modo canción/playlist/video) NO vive aquí: se pasa aparte al descargador.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import platformdirs

from easytube import APP_NAME

log = logging.getLogger(__name__)

AUDIO_FORMATS = ("opus", "mp3", "m4a", "flac", "wav")
VIDEO_CONTAINERS = ("mp4", "mkv", "webm")
VIDEO_HEIGHTS = (480, 720, 1080, 1440, 2160)
JS_RUNTIMES = ("auto", "deno", "node")


def _default_music_dir() -> str:
    return str(Path(platformdirs.user_music_dir()) / APP_NAME)


def _default_video_dir() -> str:
    return str(Path(platformdirs.user_videos_dir()) / APP_NAME)


@dataclass
class Settings:
    # Audio
    audio_format: str = "opus"
    audio_quality: int = 0  # 0 = mejor calidad VBR, 10 = peor

    # Video
    video_max_height: int = 1080
    video_container: str = "mp4"

    # Extras
    embed_thumbnail: bool = True
    add_metadata: bool = True
    square_cover: bool = True  # música: portada cuadrada (recorte al centro)
    normalize_audio: bool = False  # música: volumen parejo (loudnorm, -14 LUFS)
    sponsorblock: bool = False  # quitar patrocinios y partes sin música (SponsorBlock)
    sync_playlists: bool = True  # playlists: descargar solo lo nuevo

    # Carpetas de destino
    music_dir: str = ""
    video_dir: str = ""

    # Comportamiento
    check_updates: bool = True  # buscar versión nueva de yt-dlp al iniciar
    notifications: bool = True  # notificación del sistema al terminar
    clipboard_watch: bool = True  # ofrecer pegar enlaces copiados

    # Herramientas externas
    js_runtime: str = "auto"  # auto = Deno y, si no está, Node
    ffmpeg_location: str = ""  # vacío = buscar ffmpeg en el PATH

    def __post_init__(self) -> None:
        if not self.music_dir:
            self.music_dir = _default_music_dir()
        if not self.video_dir:
            self.video_dir = _default_video_dir()

    def validated(self) -> "Settings":
        """Corrige valores inválidos (por ejemplo, editados a mano en el JSON)."""
        default = Settings()
        if self.audio_format not in AUDIO_FORMATS:
            self.audio_format = default.audio_format
        if not isinstance(self.audio_quality, int) or not 0 <= self.audio_quality <= 10:
            self.audio_quality = default.audio_quality
        if self.video_max_height not in VIDEO_HEIGHTS:
            self.video_max_height = default.video_max_height
        if self.video_container not in VIDEO_CONTAINERS:
            self.video_container = default.video_container
        if self.js_runtime not in JS_RUNTIMES:
            self.js_runtime = default.js_runtime
        self.embed_thumbnail = bool(self.embed_thumbnail)
        self.square_cover = bool(self.square_cover)
        self.normalize_audio = bool(self.normalize_audio)
        self.sponsorblock = bool(self.sponsorblock)
        self.sync_playlists = bool(self.sync_playlists)
        self.check_updates = bool(self.check_updates)
        self.notifications = bool(self.notifications)
        self.clipboard_watch = bool(self.clipboard_watch)
        self.add_metadata = bool(self.add_metadata)
        return self


def data_dir() -> Path:
    """Datos de la app (cola guardada, miniaturas). ~/.local/share/EasyTube en Linux."""
    return Path(platformdirs.user_data_dir(APP_NAME, appauthor=False))


def config_path() -> Path:
    """~/.config/EasyTube/settings.json en Linux, %LOCALAPPDATA%\\EasyTube en Windows."""
    return Path(platformdirs.user_config_dir(APP_NAME, appauthor=False)) / "settings.json"


def save_settings(settings: Settings, path: Path | None = None) -> None:
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(settings), indent=4, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)  # escritura atómica: nunca queda un JSON a medias


def load_settings(path: Path | None = None) -> Settings:
    path = path or config_path()

    if not path.exists():
        settings = Settings()
        save_settings(settings, path)
        return settings

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("el JSON no es un objeto")
    except (OSError, ValueError) as exc:
        log.warning("settings.json dañado (%s); se usan valores por defecto", exc)
        path.replace(path.with_suffix(".json.bak"))
        settings = Settings()
        save_settings(settings, path)
        return settings

    # Ignora llaves desconocidas o viejas en lugar de tronar con TypeError
    known = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in data.items() if k in known}).validated()

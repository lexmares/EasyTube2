"""Vista previa: obtiene título, autor, duración y miniatura sin descargar."""

from __future__ import annotations

from dataclasses import dataclass

import yt_dlp
from yt_dlp.utils import DownloadError

from easytube.core.config import Settings
from easytube.core.downloader import friendly_error
from easytube.core.options import Mode, js_runtimes_for

MAX_THUMBNAIL_BYTES = 5 * 1024 * 1024


class InfoError(Exception):
    """Error ya traducido a un mensaje entendible."""


@dataclass
class MediaInfo:
    url: str
    title: str
    uploader: str = ""
    duration: int | None = None  # segundos
    thumbnail_url: str = ""
    is_playlist: bool = False
    entry_count: int | None = None

    @property
    def subtitle(self) -> str:
        parts = []
        if self.uploader:
            parts.append(self.uploader)
        if self.is_playlist:
            n = self.entry_count
            parts.append(f"{n} elementos" if n is not None else "Playlist")
        elif self.duration:
            parts.append(format_duration(self.duration))
        return "  ·  ".join(parts)


def format_duration(seconds: float | None) -> str:
    if not seconds:
        return ""
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class _SilentLogger:
    def __init__(self):
        self.errors: list[str] = []

    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass

    def error(self, msg):
        self.errors.append(msg)


def _pick_thumbnail(data: dict) -> str:
    if data.get("thumbnail"):
        return data["thumbnail"]
    thumbs = [t for t in (data.get("thumbnails") or []) if t.get("url")]
    if not thumbs:
        return ""
    # yt-dlp los ordena de peor a mejor; evitamos imágenes gigantes si traen ancho
    sized = [t for t in thumbs if t.get("width") and t["width"] <= 1280]
    return (sized or thumbs)[-1]["url"]


def info_options(settings: Settings, mode: Mode) -> dict:
    return {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": not mode.is_playlist,
        "extract_flat": "in_playlist",  # en playlists no abre cada video: es rápido
        "ignore_no_formats_error": True,
        "js_runtimes": js_runtimes_for(settings.js_runtime),
        "socket_timeout": 15,
    }


def fetch_info(url: str, settings: Settings, mode: Mode, extra_opts: dict | None = None) -> MediaInfo:
    logger = _SilentLogger()
    opts = info_options(settings, mode) | {"logger": logger} | (extra_opts or {})
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            data = ydl.extract_info(url.strip(), download=False)
    except DownloadError as exc:
        raise InfoError(friendly_error(str(exc))) from exc
    except Exception as exc:
        raise InfoError(f"No se pudo leer el enlace: {exc}") from exc

    if not data:
        raise InfoError(friendly_error(logger.errors[-1]) if logger.errors
                        else "No se encontró información.")

    is_playlist = data.get("_type") == "playlist"
    entries = [e for e in (data.get("entries") or []) if e] if is_playlist else []
    thumbnail = _pick_thumbnail(data)
    if not thumbnail and entries:
        thumbnail = _pick_thumbnail(entries[0])

    return MediaInfo(
        url=url.strip(),
        title=data.get("title") or data.get("id") or url,
        uploader=(data.get("artist") or data.get("uploader") or data.get("channel")
                  or data.get("playlist_uploader") or ""),
        duration=data.get("duration"),
        thumbnail_url=thumbnail,
        is_playlist=is_playlist,
        entry_count=data.get("playlist_count") or (len(entries) if is_playlist else None),
    )


def fetch_thumbnail(url: str, extra_opts: dict | None = None) -> bytes | None:
    """Descarga la miniatura con la capa de red de yt-dlp (respeta proxys y certificados)."""
    if not url:
        return None
    opts = {"quiet": True, "no_warnings": True, "socket_timeout": 10} | (extra_opts or {})
    try:
        with yt_dlp.YoutubeDL(opts) as ydl, ydl.urlopen(url) as response:
            data = response.read(MAX_THUMBNAIL_BYTES + 1)
    except Exception:
        return None
    return data if 0 < len(data) <= MAX_THUMBNAIL_BYTES else None


_extractors = None


def is_supported_url(text: str) -> bool:
    """True si yt-dlp tiene un extractor específico para el enlace (YouTube,
    SoundCloud, Vimeo, Bandcamp…). Se ignora el extractor genérico para no
    ofrecer cualquier página web copiada."""
    global _extractors
    url = (text or "").strip()
    if not url.startswith(("http://", "https://")) or len(url) > 2048 or any(c.isspace() for c in url):
        return False
    if _extractors is None:
        from yt_dlp.extractor import gen_extractor_classes
        _extractors = [ie for ie in gen_extractor_classes() if ie.ie_key() != "Generic"]
    return any(ie.suitable(url) for ie in _extractors)

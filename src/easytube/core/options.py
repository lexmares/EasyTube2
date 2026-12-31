"""Traduce la configuración de EasyTube a opciones de yt_dlp.YoutubeDL.

Equivalencias con la versión de consola (EasyTube 1):
    -x --audio-format X --audio-quality Q  ->  postprocesador FFmpegExtractAudio
    --add-metadata                         ->  postprocesador FFmpegMetadata
    --embed-thumbnail                      ->  writethumbnail + EmbedThumbnail
    -f ... --merge-output-format X         ->  format + merge_output_format
    -o plantilla                           ->  paths + outtmpl
"""

from __future__ import annotations

from enum import Enum

from yt_dlp.postprocessor.metadataparser import MetadataParserPP

from easytube.core.config import Settings
from easytube.core.system_check import normalize_ffmpeg_location


class Mode(str, Enum):
    SONG = "song"
    PLAYLIST = "playlist"  # álbum o playlist de música
    VIDEO = "video"
    VIDEO_PLAYLIST = "video_playlist"

    @property
    def label(self) -> str:
        return {
            "song": "Canción", "playlist": "Álbum / playlist",
            "video": "Video", "video_playlist": "Playlist de videos",
        }[self.value]

    @property
    def is_playlist(self) -> bool:
        return self in (Mode.PLAYLIST, Mode.VIDEO_PLAYLIST)

    @property
    def is_video(self) -> bool:
        return self in (Mode.VIDEO, Mode.VIDEO_PLAYLIST)

    def as_playlist(self) -> "Mode":
        """El modo de playlist equivalente (música -> álbum, video -> playlist de videos)."""
        return Mode.VIDEO_PLAYLIST if self.is_video else Mode.PLAYLIST


# Formatos donde yt-dlp puede incrustar la miniatura
_THUMB_AUDIO = {"opus", "mp3", "m4a", "flac"}
_THUMB_VIDEO = {"mp4", "mkv"}

OUTTMPL_SONG = "Singles/%(title)s.%(ext)s"
OUTTMPL_PLAYLIST = "%(playlist_title,playlist|Playlist)s/%(playlist_index|0)02d - %(title)s.%(ext)s"
OUTTMPL_VIDEO = "%(title)s.%(ext)s"
OUTTMPL_VIDEO_PLAYLIST = OUTTMPL_PLAYLIST  # una carpeta por playlist, numerada


def js_runtimes_for(choice: str) -> dict[str, dict]:
    """Runtimes de JavaScript que yt-dlp puede usar para los retos de YouTube.

    yt-dlp busca Deno primero en la carpeta de scripts del entorno virtual
    (donde lo deja `pip install yt-dlp[deno]`) y después en el PATH.
    """
    if choice == "deno":
        return {"deno": {}}
    if choice == "node":
        return {"node": {}}
    return {"deno": {}, "node": {}}  # auto: el primero disponible


def wants_square_cover(settings: Settings, mode: Mode) -> bool:
    """Música (canción o álbum) con portada incrustada -> carátula cuadrada.
    Los videos conservan la miniatura rectangular."""
    return (not mode.is_video and settings.square_cover and settings.embed_thumbnail
            and settings.audio_format in _THUMB_AUDIO)


# SponsorBlock: categorías que se quitan. En música también las partes sin música
# (intros habladas, escenas de videoclip); en video se respetan intro y créditos.
SPONSORBLOCK_VIDEO = ("sponsor", "selfpromo", "interaction")
SPONSORBLOCK_MUSIC = (*SPONSORBLOCK_VIDEO, "music_offtopic")


def wants_normalize(settings: Settings, mode: Mode) -> bool:
    return settings.normalize_audio and not mode.is_video


def build_options(settings: Settings, mode: Mode, *, playlist_items: str = "",
                  download_archive: str | None = None) -> dict:
    opts: dict = {
        "noplaylist": not mode.is_playlist,
        # En playlists, un video borrado o privado no detiene todo lo demás
        "ignoreerrors": "only_download" if mode.is_playlist else False,
        "js_runtimes": js_runtimes_for(settings.js_runtime),
        "noprogress": True,  # el progreso lo mostramos nosotros con hooks
        "quiet": True,
        "no_warnings": False,
        "postprocessors": [],
    }

    ffmpeg_location = normalize_ffmpeg_location(settings.ffmpeg_location)
    if ffmpeg_location:
        opts["ffmpeg_location"] = ffmpeg_location  # sin comillas, con ~ expandido
    if playlist_items and mode.is_playlist:
        opts["playlist_items"] = playlist_items  # solo los elementos elegidos
    if download_archive and mode.is_playlist:
        opts["download_archive"] = download_archive  # sincronizar: omitir lo ya descargado

    if mode.is_video:
        h = settings.video_max_height
        opts["format"] = f"bv*[height<={h}]+ba/b[height<={h}]/b"
        opts["merge_output_format"] = settings.video_container
        opts["paths"] = {"home": settings.video_dir}
        opts["outtmpl"] = {"default": OUTTMPL_VIDEO_PLAYLIST if mode.is_playlist else OUTTMPL_VIDEO}
        if settings.video_container in ("mp4", "mkv"):
            # merge_output_format solo aplica cuando se unen audio y video;
            # si el sitio entrega un solo archivo, el remux lo deja en el contenedor pedido
            opts["postprocessors"].append({
                "key": "FFmpegVideoRemuxer",
                "preferedformat": settings.video_container,
            })
        can_embed_thumb = settings.video_container in _THUMB_VIDEO
    else:
        opts["format"] = "bestaudio/best"
        opts["paths"] = {"home": settings.music_dir}
        opts["outtmpl"] = {"default": OUTTMPL_PLAYLIST if mode is Mode.PLAYLIST else OUTTMPL_SONG}
        opts["postprocessors"].append({
            "key": "FFmpegExtractAudio",
            "preferredcodec": settings.audio_format,
            "preferredquality": str(settings.audio_quality),
        })
        can_embed_thumb = settings.audio_format in _THUMB_AUDIO

    # Número de pista en álbumes / playlists de música.
    # YouTube no entrega "track_number", así que lo tomamos de la posición en la
    # playlist. Si el sitio sí trae su propio número de pista, se respeta ese.
    # Equivale a: --parse-metadata "%(track_number,playlist_index)s:(?P<track_number>\d+)"
    if settings.add_metadata and mode is Mode.PLAYLIST:
        opts["postprocessors"].append({
            "key": "MetadataParser",
            "when": "pre_process",
            "actions": [(
                MetadataParserPP.Actions.INTERPRET,
                "%(track_number,playlist_index)s",
                r"(?P<track_number>\d+)",
            )],
        })

    # SponsorBlock: un paso consulta los segmentos y ModifyChapters los recorta.
    # ModifyChapters debe ir antes de FFmpegMetadata (mismo orden que el CLI).
    if settings.sponsorblock:
        categories = set(SPONSORBLOCK_VIDEO if mode.is_video else SPONSORBLOCK_MUSIC)
        opts["postprocessors"].append({
            "key": "SponsorBlock", "categories": categories, "when": "after_filter",
        })
        opts["postprocessors"].append({
            "key": "ModifyChapters", "remove_sponsor_segments": categories,
        })

    # FFmpegMetadata va después de la conversión de audio (igual que en el CLI)
    if settings.add_metadata:
        opts["postprocessors"].append({
            "key": "FFmpegMetadata",
            "add_metadata": True,
            "add_chapters": mode.is_video,
        })

    if settings.embed_thumbnail and can_embed_thumb:
        opts["writethumbnail"] = True
        opts["outtmpl"]["pl_thumbnail"] = ""  # no guardar la portada de la playlist suelta
        opts["postprocessors"].append({
            "key": "EmbedThumbnail",
            "already_have_thumbnail": False,  # borra la imagen después de incrustarla
        })

    return opts

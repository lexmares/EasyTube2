import yt_dlp

from easytube.core.config import Settings
from easytube.core.downloader import Downloader, friendly_error
from easytube.core.options import Mode, build_options


def keys(opts):
    return [pp["key"] for pp in opts["postprocessors"]]


def test_cancion_extrae_audio_sin_playlist():
    opts = build_options(Settings(audio_format="mp3", audio_quality=2), Mode.SONG)
    assert opts["noplaylist"] is True
    assert opts["format"] == "bestaudio/best"
    assert keys(opts) == ["FFmpegExtractAudio", "FFmpegMetadata", "EmbedThumbnail"]
    assert opts["postprocessors"][0]["preferredcodec"] == "mp3"
    assert opts["postprocessors"][0]["preferredquality"] == "2"
    assert opts["outtmpl"]["default"].startswith("Singles/")


def test_playlist_no_se_detiene_por_un_error():
    opts = build_options(Settings(), Mode.PLAYLIST)
    assert opts["noplaylist"] is False
    assert opts["ignoreerrors"] == "only_download"
    assert "%(playlist_index" in opts["outtmpl"]["default"]


def test_video_usa_resolucion_y_contenedor():
    opts = build_options(Settings(video_max_height=720, video_container="mkv"), Mode.VIDEO)
    assert "height<=720" in opts["format"]
    assert opts["merge_output_format"] == "mkv"
    assert "FFmpegExtractAudio" not in keys(opts)


def test_sin_miniatura_en_formatos_que_no_la_soportan():
    assert "EmbedThumbnail" not in keys(build_options(Settings(audio_format="wav"), Mode.SONG))
    assert "EmbedThumbnail" not in keys(build_options(Settings(video_container="webm"), Mode.VIDEO))


def test_runtimes_de_javascript():
    assert build_options(Settings(), Mode.SONG)["js_runtimes"] == {"deno": {}, "node": {}}
    assert build_options(Settings(js_runtime="node"), Mode.SONG)["js_runtimes"] == {"node": {}}


def test_yt_dlp_acepta_las_opciones(tmp_path):
    """Crea un YoutubeDL real con cada modo: falla si alguna opción es inválida."""
    for mode in Mode:
        dl = Downloader(Settings(music_dir=str(tmp_path), video_dir=str(tmp_path)), mode)
        with yt_dlp.YoutubeDL(dl.build_options()) as ydl:
            assert ydl.params["js_runtimes"]


def test_la_descarga_no_modifica_la_configuracion_original():
    settings = Settings()
    dl = Downloader(settings, Mode.VIDEO)
    dl.settings.audio_format = "wav"
    assert settings.audio_format == "opus"


def test_url_vacia():
    result = Downloader(Settings(), Mode.SONG).run("   ")
    assert not result.success


def test_errores_amigables():
    assert "FFmpeg" in friendly_error("ERROR: Postprocessing: ffmpeg not found. Please install")
    assert friendly_error("ERROR: algo raro") == "algo raro"


def test_portada_cuadrada_solo_en_musica():
    from easytube.core.options import wants_square_cover
    s = Settings()
    assert wants_square_cover(s, Mode.SONG)
    assert wants_square_cover(s, Mode.PLAYLIST)
    assert not wants_square_cover(s, Mode.VIDEO)
    assert not wants_square_cover(Settings(square_cover=False), Mode.SONG)
    assert not wants_square_cover(Settings(embed_thumbnail=False), Mode.SONG)
    assert not wants_square_cover(Settings(audio_format="wav"), Mode.SONG)


def test_playlist_de_videos():
    opts = build_options(Settings(video_max_height=720, video_container="mp4"), Mode.VIDEO_PLAYLIST)
    assert opts["noplaylist"] is False
    assert opts["ignoreerrors"] == "only_download"
    assert "height<=720" in opts["format"]
    assert opts["merge_output_format"] == "mp4"
    assert "%(playlist_index" in opts["outtmpl"]["default"]
    assert "FFmpegExtractAudio" not in keys(opts)
    assert opts["paths"]["home"] == Settings().video_dir


def test_modos_equivalentes_de_playlist():
    from easytube.core.options import wants_square_cover
    assert Mode.SONG.as_playlist() is Mode.PLAYLIST
    assert Mode.VIDEO.as_playlist() is Mode.VIDEO_PLAYLIST
    assert Mode.VIDEO_PLAYLIST.is_video and Mode.VIDEO_PLAYLIST.is_playlist
    assert not wants_square_cover(Settings(), Mode.VIDEO_PLAYLIST)  # videos: miniatura 16:9


def test_numero_de_pista_solo_en_albumes():
    album = build_options(Settings(), Mode.PLAYLIST)
    assert "MetadataParser" in keys(album)
    parser = next(pp for pp in album["postprocessors"] if pp["key"] == "MetadataParser")
    assert parser["when"] == "pre_process"  # antes de FFmpegMetadata
    for mode in (Mode.SONG, Mode.VIDEO, Mode.VIDEO_PLAYLIST):
        assert "MetadataParser" not in keys(build_options(Settings(), mode))
    assert "MetadataParser" not in keys(build_options(Settings(add_metadata=False), Mode.PLAYLIST))


def test_numero_de_pista_desde_la_posicion_en_la_playlist():
    def track(info):
        with yt_dlp.YoutubeDL(build_options(Settings(), Mode.PLAYLIST)) as ydl:
            info, _ = ydl.pre_process({"id": "x", "title": "t", **info}, "pre_process")
        return info.get("track_number")

    assert track({"playlist_index": 3}) == "3"
    assert track({"playlist_index": 3, "track_number": 7}) == "7"  # se respeta el del sitio
    assert track({}) is None  # sin datos no se inventa nada

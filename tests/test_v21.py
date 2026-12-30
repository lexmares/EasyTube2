"""Pruebas de la versión 2.1: sincronización, selección, normalización, SponsorBlock e historial."""

import json
import re
import shutil
import subprocess

import pytest
import yt_dlp

from easytube.core import history, sync
from easytube.core.config import Settings
from easytube.core.downloader import Downloader
from easytube.core.info import fetch_info
from easytube.core.normalize import NormalizeAudioPP
from easytube.core.options import Mode, build_options
from easytube.core.queue import DownloadQueue, QueueItem
from easytube.core.queue_store import load_queue, save_queue

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requiere ffmpeg")


def keys(opts):
    return [pp["key"] for pp in opts["postprocessors"]]


# ---------------------------------------------------------------- opciones
def test_seleccion_y_sincronizacion_solo_en_playlists():
    opts = build_options(Settings(), Mode.PLAYLIST, playlist_items="1-3,5", download_archive="/a.txt")
    assert opts["playlist_items"] == "1-3,5" and opts["download_archive"] == "/a.txt"
    single = build_options(Settings(), Mode.SONG, playlist_items="1", download_archive="/a.txt")
    assert "playlist_items" not in single and "download_archive" not in single


def test_sponsorblock_categorias_y_orden():
    music = build_options(Settings(sponsorblock=True), Mode.SONG)
    assert keys(music).index("ModifyChapters") < keys(music).index("FFmpegMetadata")
    sb = next(pp for pp in music["postprocessors"] if pp["key"] == "SponsorBlock")
    assert sb["when"] == "after_filter" and "music_offtopic" in sb["categories"]
    video = build_options(Settings(sponsorblock=True), Mode.VIDEO)
    sb = next(pp for pp in video["postprocessors"] if pp["key"] == "SponsorBlock")
    assert "music_offtopic" not in sb["categories"] and "sponsor" in sb["categories"]
    assert "SponsorBlock" not in keys(build_options(Settings(), Mode.SONG))


def test_yt_dlp_acepta_sponsorblock_y_seleccion(tmp_path):
    s = Settings(sponsorblock=True, music_dir=str(tmp_path))
    with yt_dlp.YoutubeDL(build_options(s, Mode.PLAYLIST, playlist_items="2,4")) as ydl:
        names = [type(p).__name__ for p in ydl._pps["post_process"]]
        assert "ModifyChaptersPP" in names
        assert any(type(p).__name__ == "SponsorBlockPP" for p in ydl._pps["after_filter"])


# ---------------------------------------------------------------- sincronización
def test_registro_por_playlist_y_tipo(tmp_path):
    a = sync.archive_path("https://music.youtube.com/playlist?list=OLAK5uy_abc", Mode.PLAYLIST, tmp_path)
    a2 = sync.archive_path("https://www.youtube.com/watch?v=x&list=OLAK5uy_abc", Mode.PLAYLIST, tmp_path)
    b = sync.archive_path("https://www.youtube.com/playlist?list=PLotra", Mode.PLAYLIST, tmp_path)
    v = sync.archive_path("https://www.youtube.com/playlist?list=OLAK5uy_abc", Mode.VIDEO_PLAYLIST, tmp_path)
    assert a == a2  # misma playlist aunque cambie el enlace
    assert a != b and a != v  # otra playlist, o la misma como videos: registro aparte
    a.parent.mkdir(parents=True)
    a.write_text("youtube x\n")
    assert sync.forget_all(tmp_path) == 1 and not a.parent.exists()


def test_seleccion_a_formato_de_yt_dlp():
    assert sync.indexes_to_spec([5, 1, 2, 3, 8, 7, 3]) == "1-3,5,7-8"
    assert sync.indexes_to_spec([4]) == "4"
    assert sync.indexes_to_spec([]) == ""
    assert sync.spec_count("1-3,5,7-8") == 6


# ---------------------------------------------------------------- historial
def test_historial(tmp_path):
    assert history.load_history(tmp_path) == []
    for i in range(3):
        history.add_entry(history.HistoryEntry(history.now_iso(), f"T{i}", f"https://{i}", "song",
                                               "done", files=[f"/m/x{i}.opus"]), tmp_path)
    entries = history.load_history(tmp_path)
    assert [e.title for e in entries] == ["T2", "T1", "T0"]  # lo más reciente primero
    assert entries[0].folder == "/m"
    history.clear_history(tmp_path)
    assert history.load_history(tmp_path) == []
    history.history_path(tmp_path).write_text("{ roto", encoding="utf-8")
    assert history.load_history(tmp_path) == []


def test_historial_conserva_un_maximo(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "MAX_ENTRIES", 5)
    for i in range(8):
        history.add_entry(history.HistoryEntry("d", str(i), "u", "song", "done"), tmp_path)
    assert [e.title for e in history.load_history(tmp_path)] == ["7", "6", "5", "4", "3"]


# ---------------------------------------------------------------- cola guardada
def test_cola_guarda_seleccion_y_sincronizacion(tmp_path):
    q = DownloadQueue()
    q.add(QueueItem("https://p", Mode.PLAYLIST, playlist_items="2,4-6", sync=True))
    save_queue(q, tmp_path)
    item = load_queue(tmp_path).items[0]
    assert item.playlist_items == "2,4-6" and item.sync is True
    # Una cola guardada por una versión anterior (sin esos campos) sigue cargando
    (tmp_path / "queue.json").write_text(json.dumps({"items": [{"url": "https://a", "mode": "song"}]}))
    old = load_queue(tmp_path).items[0]
    assert old.playlist_items == "" and old.sync is False


# ---------------------------------------------------------------- lista de elementos
def test_lista_de_elementos_con_numeros_originales(monkeypatch):
    data = {"_type": "playlist", "title": "Álbum", "playlist_count": 4, "entries": [
        {"title": "Uno", "duration": 200}, None, {"title": "Tres"}, {"id": "abc"}]}
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", lambda self, url, download=False: data)
    info = fetch_info("https://www.youtube.com/playlist?list=PLx", Settings(), Mode.PLAYLIST)
    assert [(e.index, e.title) for e in info.entries] == [(1, "Uno"), (3, "Tres"), (4, "abc")]
    assert info.entries[0].duration == 200


# ---------------------------------------------------------------- normalización (FFmpeg real)
def _loudness(path) -> float:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1])


def _probe(path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                          "stream=codec_name,sample_rate", "-of", "json", str(path)],
                         capture_output=True, text=True).stdout
    return json.loads(out)["streams"][0]


@needs_ffmpeg
@pytest.mark.parametrize("ext,codec,rate", [("opus", "opus", "48000"), ("mp3", "mp3", "44100"),
                                            ("m4a", "aac", "44100"), ("flac", "flac", "44100")])
def test_normalizar_volumen(tmp_path, ext, codec, rate):
    path = tmp_path / f"cancion.{ext}"
    enc = {"opus": "libopus", "mp3": "libmp3lame", "m4a": "aac", "flac": "flac"}[ext]
    # Tono muy bajito (unos -36 LUFS) de 12 segundos
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=12:sample_rate=44100", "-af", "volume=-30dB",
                    "-c:a", enc, str(path)], check=True)
    before = _loudness(path)
    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        NormalizeAudioPP(ydl).run({"filepath": str(path), "ext": ext})
    after = _loudness(path)
    assert before < -30
    assert -15.5 < after < -12.5, after  # objetivo: -14 LUFS
    info = _probe(path)
    assert info["codec_name"] == codec and info["sample_rate"] == rate
    assert not list(tmp_path.glob("*.temp.*"))


# ---------------------------------------------------------------- descarga real (archivo local)
@needs_ffmpeg
def test_descarga_normalizada_y_sincronizada(tmp_path):
    video = tmp_path / "pista.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=8:size=160x90",
                    "-f", "lavfi", "-i", "sine=frequency=330:duration=8", "-af", "volume=-28dB",
                    "-c:v", "libx264", "-c:a", "aac", "-shortest", str(video)], check=True)

    class Local(Downloader):
        def build_options(self):
            return super().build_options() | {"enable_file_urls": True}

    s = Settings(music_dir=str(tmp_path / "musica"), embed_thumbnail=False, normalize_audio=True)
    archive = str(tmp_path / "archives" / "musica-x.txt")
    stages = []
    first = Local(s, Mode.PLAYLIST, archive=archive,
                  on_progress=lambda p: stages.append(p.postprocessor)).run(video.as_uri())
    assert first.success and len(first.files) == 1, first
    assert "NormalizeAudio" in stages  # la interfaz puede mostrar "Normalizando volumen…"
    assert -15.5 < _loudness(first.files[0]) < -12.5

    second = Local(s, Mode.PLAYLIST, archive=archive).run(video.as_uri())
    assert second.success and second.files == [] and second.skipped == 1
    assert second.message.startswith("Nada nuevo")

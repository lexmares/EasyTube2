import os
import shutil
import stat

import pytest

from easytube.core.config import Settings
from easytube.core.options import Mode, build_options
from easytube.core.system_check import check_ffmpeg, clean_path, normalize_ffmpeg_location

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or os.name == "nt",
                                reason="requiere ffmpeg (prueba de Linux)")


@pytest.fixture
def ffdir(tmp_path):
    """Carpeta con espacios que tiene ffmpeg y ffprobe de verdad."""
    d = tmp_path / "mi ffmpeg"
    d.mkdir()
    for name in ("ffmpeg", "ffprobe"):
        shutil.copy2(shutil.which(name), d / name)
    return d


def test_limpieza_de_rutas(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert clean_path('  "/opt/ff/ffmpeg"  ') == "/opt/ff/ffmpeg"
    assert clean_path("'/opt/ff/ffmpeg'") == "/opt/ff/ffmpeg"
    assert clean_path("~/ff/ffmpeg") == str(tmp_path / "ff" / "ffmpeg")
    assert clean_path("$HOME/ff") == str(tmp_path / "ff")
    assert clean_path("   ") == "" and clean_path('""') == ""


@pytest.mark.parametrize("forma", ["archivo", "carpeta", "comillas", "eligio_ffprobe", "barra_final"])
def test_formas_validas_de_indicar_ffmpeg(ffdir, forma):
    loc = {
        "archivo": str(ffdir / "ffmpeg"),
        "carpeta": str(ffdir),
        "comillas": f'"{ffdir / "ffmpeg"}"',
        "eligio_ffprobe": str(ffdir / "ffprobe"),
        "barra_final": str(ffdir) + "/",
    }[forma]
    ffmpeg, ffprobe = check_ffmpeg(loc)
    assert ffmpeg.found and ffprobe.found, (ffmpeg.hint, ffprobe.hint)
    assert ffmpeg.path == str(ffdir / "ffmpeg")
    assert ffmpeg.version


def test_ruta_con_virgulilla(ffdir, monkeypatch):
    monkeypatch.setenv("HOME", str(ffdir.parent))
    ffmpeg, _ = check_ffmpeg("~/mi ffmpeg/ffmpeg")
    assert ffmpeg.found


def test_sin_permiso_de_ejecucion(ffdir):
    exe = ffdir / "ffmpeg"
    exe.chmod(exe.stat().st_mode & ~(stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))
    ffmpeg, _ = check_ffmpeg(str(exe))
    assert not ffmpeg.found and "chmod +x" in ffmpeg.hint


def test_archivo_que_no_es_ffmpeg(tmp_path):
    fake = tmp_path / "ffmpeg"
    fake.write_text("#!/bin/sh\necho hola\n")
    fake.chmod(0o755)
    ffmpeg, _ = check_ffmpeg(str(fake))
    assert not ffmpeg.found and "no parece ser ffmpeg" in ffmpeg.hint


def test_ruta_inexistente_y_carpeta_vacia(tmp_path):
    ffmpeg, _ = check_ffmpeg(str(tmp_path / "no-existe"))
    assert not ffmpeg.found and "no existe" in ffmpeg.hint
    ffmpeg, _ = check_ffmpeg(str(tmp_path))
    assert not ffmpeg.found and "No hay un programa ffmpeg" in ffmpeg.hint


def test_falta_ffprobe(ffdir):
    (ffdir / "ffprobe").unlink()
    ffmpeg, ffprobe = check_ffmpeg(str(ffdir))
    assert ffmpeg.found and not ffprobe.found and "Falta ffprobe" in ffprobe.hint


def test_yt_dlp_recibe_la_ruta_limpia(ffdir):
    opts = build_options(Settings(ffmpeg_location=f'"{ffdir / "ffprobe"}"'), Mode.SONG)
    assert opts["ffmpeg_location"] == str(ffdir)  # eligió ffprobe: se usa la carpeta
    assert "ffmpeg_location" not in build_options(Settings(ffmpeg_location="  "), Mode.SONG)
    assert normalize_ffmpeg_location(str(ffdir / "ffmpeg")) == str(ffdir / "ffmpeg")


def test_sin_ruta_usa_el_del_sistema():
    ffmpeg, ffprobe = check_ffmpeg("")
    assert ffmpeg.found and ffprobe.found


def test_yt_dlp_usa_de_verdad_la_ruta_configurada(ffdir, tmp_path):
    """Descarga real (archivo local) con FFmpeg solo en la carpeta configurada."""
    import subprocess
    from easytube.core.downloader import Downloader
    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=2",
                    "-c:a", "aac", str(video)], check=True)

    class Local(Downloader):
        def build_options(self):
            return super().build_options() | {"enable_file_urls": True}

    s = Settings(music_dir=str(tmp_path / "m"), embed_thumbnail=False,
                 ffmpeg_location=f"'{ffdir}'", audio_format="mp3")
    env_path = os.environ["PATH"]
    try:
        os.environ["PATH"] = "/nonexistent"  # el FFmpeg del sistema queda fuera de alcance
        result = Local(s, Mode.SONG).run(video.as_uri())
    finally:
        os.environ["PATH"] = env_path
    assert result.success and result.files[0].endswith(".mp3"), result

import shutil
import subprocess

import pytest

from easytube.core.config import Settings
from easytube.core.info import InfoError, MediaInfo, fetch_info, fetch_thumbnail, format_duration
from easytube.core.options import Mode

LOCAL = {"enable_file_urls": True}


def test_formato_de_duracion():
    assert format_duration(None) == ""
    assert format_duration(65) == "1:05"
    assert format_duration(3725) == "1:02:05"


def test_subtitulo():
    assert MediaInfo("u", "t", uploader="Artista", duration=200).subtitle == "Artista  ·  3:20"
    assert MediaInfo("u", "t", is_playlist=True, entry_count=12).subtitle == "12 elementos"


def test_enlace_invalido_da_error_entendible():
    with pytest.raises(InfoError):
        fetch_info("esto no es un enlace", Settings(), Mode.SONG)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requiere ffmpeg")
def test_info_y_miniatura_de_archivo_local(tmp_path):
    video = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=duration=2:size=320x180:rate=10", "-c:v", "libx264", str(video)],
                   check=True)
    info = fetch_info(video.as_uri(), Settings(), Mode.VIDEO, extra_opts=LOCAL)
    assert info.title == "clip"
    assert not info.is_playlist

    image = tmp_path / "thumb.jpg"
    image.write_bytes(b"\xff\xd8\xff" + b"0" * 100)
    assert fetch_thumbnail(image.as_uri(), extra_opts=LOCAL).startswith(b"\xff\xd8")
    assert fetch_thumbnail("") is None

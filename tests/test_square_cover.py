import shutil
import subprocess

import pytest
import yt_dlp

from easytube.core.square_cover import SquareCoverPP

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requiere ffmpeg")


def _size(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return tuple(int(x) for x in out.strip().split(","))


def test_recorta_al_centro_sin_escalar(tmp_path):
    thumb = tmp_path / "cancion.webp"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=blue:s=1280x720",
                    "-frames:v", "1", str(thumb)], check=True)
    info = {"thumbnails": [{"url": "x", "filepath": str(thumb)}],
            "__files_to_move": {str(thumb): "/final/cancion.webp"}}

    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        to_delete, info = SquareCoverPP(ydl).run(info)

    new = info["thumbnails"][0]["filepath"]
    assert new.endswith("cancion.square.jpg")
    assert _size(new) == (720, 720)  # el lado corto se conserva: no hay reescalado
    assert to_delete == [str(thumb)]
    assert info["__files_to_move"] == {new: "/final/cancion.square.jpg"}

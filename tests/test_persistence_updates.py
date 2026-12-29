import json

from easytube.core.info import is_supported_url
from easytube.core.options import Mode
from easytube.core.queue import DownloadQueue, ItemStatus, QueueItem
from easytube.core.queue_store import load_queue, save_queue
from easytube.core.updater import UpdateInfo, parse_version, update_command


# ---------------------------------------------------------------- cola guardada
def test_guardar_y_recuperar_cola(tmp_path):
    q = DownloadQueue()
    q.add(QueueItem("https://a", Mode.SONG, title="A", thumbnail=b"\xff\xd8img"))
    q.add(QueueItem("https://b", Mode.VIDEO_PLAYLIST, title="B", status=ItemStatus.DOWNLOADING,
                    message="50%"))
    q.add(QueueItem("https://c", Mode.PLAYLIST, status=ItemStatus.DONE, message="Listo",
                    files=["/m/c.opus"]))
    save_queue(q, tmp_path)

    r = load_queue(tmp_path)
    assert [i.url for i in r.items] == ["https://a", "https://b", "https://c"]
    assert r.items[0].thumbnail == b"\xff\xd8img"
    assert r.items[1].mode is Mode.VIDEO_PLAYLIST
    # lo que se estaba descargando vuelve como pendiente y sin mensaje viejo
    assert r.items[1].status is ItemStatus.PENDING and r.items[1].message == ""
    assert r.items[2].status is ItemStatus.DONE and r.items[2].files == ["/m/c.opus"]
    assert r.pending_count == 2


def test_borra_miniaturas_que_ya_no_se_usan(tmp_path):
    q = DownloadQueue()
    a = q.add(QueueItem("https://a", Mode.SONG, thumbnail=b"x"))
    save_queue(q, tmp_path)
    assert len(list((tmp_path / "thumbs").glob("*.img"))) == 1
    q.remove(a.id)
    save_queue(q, tmp_path)
    assert list((tmp_path / "thumbs").glob("*.img")) == []


def test_cola_danada_o_inexistente(tmp_path):
    assert len(load_queue(tmp_path)) == 0
    (tmp_path / "queue.json").write_text("{ roto", encoding="utf-8")
    assert len(load_queue(tmp_path)) == 0
    (tmp_path / "queue.json").write_text(json.dumps({"items": [
        {"url": "https://ok", "mode": "song"},
        {"url": "https://malo", "mode": "modo-inexistente"},
        {"mode": "song"},
    ]}), encoding="utf-8")
    assert [i.url for i in load_queue(tmp_path).items] == ["https://ok"]


# ---------------------------------------------------------------- actualizador
def test_comparar_versiones():
    assert parse_version("2026.08.19") == parse_version("2026.8.19") == (2026, 8, 19)
    assert UpdateInfo("2026.08.19", "2026.10.2").available
    assert not UpdateInfo("2026.10.02", "2026.10.2").available
    assert not UpdateInfo("2026.10.02.123456", "2026.10.2").available  # nightly más nueva


def test_comando_de_actualizacion_usa_el_mismo_python():
    import sys
    program, args = update_command()
    assert program == sys.executable
    assert args[:4] == ["-m", "pip", "install", "--upgrade"]
    assert args[-1] == "yt-dlp[default,deno]"


# ---------------------------------------------------------------- portapapeles
def test_detecta_enlaces_compatibles():
    assert is_supported_url("https://music.youtube.com/watch?v=Pdwjy1IVvCs")
    assert is_supported_url("https://youtu.be/dQw4w9WgXcQ")
    assert is_supported_url(" https://www.youtube.com/playlist?list=PLabc ")
    assert not is_supported_url("https://www.google.com/search?q=hola")
    assert not is_supported_url("texto cualquiera")
    assert not is_supported_url("https://youtu.be/x y")

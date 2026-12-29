from easytube.core.options import Mode
from easytube.core.queue import DownloadQueue, ItemStatus, QueueItem


def test_orden_y_siguiente_pendiente():
    q = DownloadQueue()
    a = q.add(QueueItem("https://a", Mode.SONG))
    b = q.add(QueueItem("https://b", Mode.VIDEO))
    assert q.next_pending() is a
    a.status = ItemStatus.DOWNLOADING
    assert q.active() is a
    assert q.next_pending() is b


def test_titulo_por_defecto_es_la_url():
    assert QueueItem("  https://x  ", Mode.SONG).title == "https://x"


def test_no_se_puede_quitar_la_descarga_activa():
    q = DownloadQueue()
    a = q.add(QueueItem("https://a", Mode.SONG))
    a.status = ItemStatus.DOWNLOADING
    assert not q.remove(a.id)
    a.status = ItemStatus.DONE
    assert q.remove(a.id)
    assert len(q) == 0


def test_duplicados_solo_mientras_no_termina():
    q = DownloadQueue()
    a = q.add(QueueItem("https://a", Mode.SONG))
    assert q.is_queued("https://a ", Mode.SONG)
    assert not q.is_queued("https://a", Mode.VIDEO)
    a.status = ItemStatus.DONE
    assert not q.is_queued("https://a", Mode.SONG)


def test_reintentar_y_limpiar():
    q = DownloadQueue()
    a = q.add(QueueItem("https://a", Mode.SONG, status=ItemStatus.ERROR, message="x"))
    b = q.add(QueueItem("https://b", Mode.SONG, status=ItemStatus.DONE))
    c = q.add(QueueItem("https://c", Mode.SONG))
    assert q.retry(a.id) and a.status is ItemStatus.PENDING and a.message == ""
    assert not q.retry(c.id)  # pendiente: nada que reintentar
    assert q.clear_finished() == [b.id]
    assert [i.id for i in q.items] == [a.id, c.id]
    assert q.pending_count == 2

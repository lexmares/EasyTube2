"""Guarda la cola en disco al cerrar y la recupera al abrir.

Formato: data_dir/queue.json con los datos de cada elemento. Las miniaturas
van aparte en data_dir/thumbs/ (una por enlace) para que el JSON sea ligero.
Un elemento que se estaba descargando al cerrar vuelve como "En espera";
yt-dlp continúa el archivo .part desde donde se quedó.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

from easytube.core.config import data_dir
from easytube.core.options import Mode
from easytube.core.queue import DownloadQueue, ItemStatus, QueueItem

log = logging.getLogger(__name__)
FORMAT_VERSION = 1


def queue_path(base: Path | None = None) -> Path:
    return (base or data_dir()) / "queue.json"


def _thumb_name(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ".img"


def save_queue(queue: DownloadQueue, base: Path | None = None) -> None:
    base = base or data_dir()
    thumbs = base / "thumbs"
    thumbs.mkdir(parents=True, exist_ok=True)

    items, used = [], set()
    for item in queue.items:
        thumb = None
        if item.thumbnail:
            thumb = _thumb_name(item.url)
            used.add(thumb)
            path = thumbs / thumb
            if not path.exists():
                path.write_bytes(item.thumbnail)
        status = ItemStatus.PENDING if item.status is ItemStatus.DOWNLOADING else item.status
        items.append({
            "url": item.url, "mode": item.mode.value, "title": item.title,
            "subtitle": item.subtitle, "status": status.value,
            "message": "" if status is ItemStatus.PENDING else item.message,
            "files": item.files, "thumbnail": thumb,
            "playlist_items": item.playlist_items, "sync": item.sync,
        })

    path = queue_path(base)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": FORMAT_VERSION, "items": items},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

    # Borra miniaturas de elementos que ya no están en la cola
    for old in thumbs.glob("*.img"):
        if old.name not in used:
            old.unlink(missing_ok=True)


def load_queue(base: Path | None = None) -> DownloadQueue:
    base = base or data_dir()
    queue = DownloadQueue()
    path = queue_path(base)
    if not path.exists():
        return queue
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("items", [])
    except (OSError, ValueError, AttributeError) as exc:
        log.warning("No se pudo leer la cola guardada: %s", exc)
        return queue

    for entry in entries:
        try:
            status = ItemStatus(entry.get("status", "pending"))
            if status is ItemStatus.DOWNLOADING:
                status = ItemStatus.PENDING
            thumb = None
            if entry.get("thumbnail"):
                thumb_path = base / "thumbs" / entry["thumbnail"]
                if thumb_path.exists():
                    thumb = thumb_path.read_bytes()
            queue.add(QueueItem(
                url=entry["url"], mode=Mode(entry["mode"]),
                title=entry.get("title", ""), subtitle=entry.get("subtitle", ""),
                thumbnail=thumb, status=status, message=entry.get("message", ""),
                files=list(entry.get("files") or []),
                playlist_items=str(entry.get("playlist_items") or ""),
                sync=bool(entry.get("sync", False)),
            ))
        except (KeyError, ValueError, TypeError) as exc:
            log.warning("Elemento de la cola ignorado (%s): %r", exc, entry)
    return queue

"""Modelo de la cola de descargas (sin interfaz, para poder probarlo)."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from enum import Enum

from easytube.core.options import Mode

_ids = itertools.count(1)


class ItemStatus(str, Enum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    DONE = "done"
    ERROR = "error"
    CANCELLED = "cancelled"

    @property
    def label(self) -> str:
        return {
            "pending": "En espera", "downloading": "Descargando", "done": "Completado",
            "error": "Error", "cancelled": "Cancelado",
        }[self.value]

    @property
    def finished(self) -> bool:
        return self in (ItemStatus.DONE, ItemStatus.ERROR, ItemStatus.CANCELLED)


@dataclass
class QueueItem:
    url: str
    mode: Mode
    title: str = ""
    subtitle: str = ""
    thumbnail: bytes | None = None
    id: int = field(default_factory=lambda: next(_ids))
    status: ItemStatus = ItemStatus.PENDING
    message: str = ""
    files: list[str] = field(default_factory=list)
    playlist_items: str = ""  # selección de elementos ("1-3,5"); vacío = todos
    sync: bool = False  # playlist: descargar solo lo que no se haya bajado antes

    def __post_init__(self) -> None:
        self.url = self.url.strip()
        if not self.title:
            self.title = self.url


class DownloadQueue:
    def __init__(self) -> None:
        self.items: list[QueueItem] = []

    def __len__(self) -> int:
        return len(self.items)

    def get(self, item_id: int) -> QueueItem | None:
        return next((i for i in self.items if i.id == item_id), None)

    def is_queued(self, url: str, mode: Mode) -> bool:
        """True si el mismo enlace y modo ya está esperando o descargándose."""
        url = url.strip()
        return any(i.url == url and i.mode is mode and not i.status.finished for i in self.items)

    def add(self, item: QueueItem) -> QueueItem:
        self.items.append(item)
        return item

    def remove(self, item_id: int) -> bool:
        item = self.get(item_id)
        if item is None or item.status is ItemStatus.DOWNLOADING:
            return False
        self.items.remove(item)
        return True

    def active(self) -> QueueItem | None:
        return next((i for i in self.items if i.status is ItemStatus.DOWNLOADING), None)

    def next_pending(self) -> QueueItem | None:
        return next((i for i in self.items if i.status is ItemStatus.PENDING), None)

    def retry(self, item_id: int) -> bool:
        item = self.get(item_id)
        if item is None or item.status not in (ItemStatus.ERROR, ItemStatus.CANCELLED):
            return False
        item.status = ItemStatus.PENDING
        item.message = ""
        return True

    def clear_finished(self) -> list[int]:
        removed = [i.id for i in self.items if i.status.finished]
        self.items = [i for i in self.items if not i.status.finished]
        return removed

    @property
    def pending_count(self) -> int:
        return sum(1 for i in self.items if i.status is ItemStatus.PENDING)

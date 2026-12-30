"""Historial de descargas: qué se descargó, cuándo y dónde quedó."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from easytube.core.config import data_dir

log = logging.getLogger(__name__)
MAX_ENTRIES = 2000


@dataclass
class HistoryEntry:
    date: str  # ISO 8601, hora local
    title: str
    url: str
    mode: str  # valor de Mode
    status: str  # "done" o "error"
    message: str = ""
    files: list[str] = field(default_factory=list)

    @property
    def folder(self) -> str:
        return str(Path(self.files[-1]).parent) if self.files else ""


def history_path(base: Path | None = None) -> Path:
    return (base or data_dir()) / "history.json"


def load_history(base: Path | None = None) -> list[HistoryEntry]:
    path = history_path(base)
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.warning("No se pudo leer el historial: %s", exc)
        return []
    entries = []
    for item in raw if isinstance(raw, list) else []:
        try:
            entries.append(HistoryEntry(
                date=item["date"], title=item.get("title", ""), url=item["url"],
                mode=item.get("mode", "song"), status=item.get("status", "done"),
                message=item.get("message", ""), files=list(item.get("files") or []),
            ))
        except (KeyError, TypeError):
            continue
    return entries


def _save(entries: list[HistoryEntry], base: Path | None) -> None:
    path = history_path(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps([asdict(e) for e in entries], indent=1, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(path)


def add_entry(entry: HistoryEntry, base: Path | None = None) -> None:
    """Agrega al principio (lo más reciente primero) y conserva los últimos MAX_ENTRIES."""
    entries = [entry, *load_history(base)][:MAX_ENTRIES]
    _save(entries, base)


def clear_history(base: Path | None = None) -> None:
    history_path(base).unlink(missing_ok=True)


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()

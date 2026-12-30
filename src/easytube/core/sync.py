"""Sincronizar playlists: al volver a descargar una playlist, solo baja lo nuevo.

Usa el "archivo de descargas" de yt-dlp (download_archive): una lista de los
videos ya descargados. Cada playlist tiene su propio archivo, así que una
canción que está en dos playlists se descarga en las dos carpetas.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from easytube.core.config import data_dir
from easytube.core.options import Mode


def archives_dir(base: Path | None = None) -> Path:
    return (base or data_dir()) / "archives"


def playlist_key(url: str) -> str:
    """Identifica la playlist por su parámetro list= (YouTube) o, si no hay, por el enlace."""
    url = url.strip()
    list_id = parse_qs(urlparse(url).query).get("list", [""])[0]
    return list_id or url


def archive_path(url: str, mode: Mode, base: Path | None = None) -> Path:
    kind = "video" if mode.is_video else "musica"
    digest = hashlib.sha1(playlist_key(url).encode("utf-8")).hexdigest()[:16]
    return archives_dir(base) / f"{kind}-{digest}.txt"


def forget_all(base: Path | None = None) -> int:
    """Borra el registro de todas las playlists. Devuelve cuántas había."""
    folder = archives_dir(base)
    count = len(list(folder.glob("*.txt"))) if folder.exists() else 0
    shutil.rmtree(folder, ignore_errors=True)
    return count


def indexes_to_spec(indexes: list[int]) -> str:
    """[1, 2, 3, 5, 7, 8] -> "1-3,5,7-8" (formato de playlist_items de yt-dlp)."""
    parts, nums = [], sorted(set(i for i in indexes if i > 0))
    i = 0
    while i < len(nums):
        start = end = nums[i]
        while i + 1 < len(nums) and nums[i + 1] == end + 1:
            i += 1
            end = nums[i]
        parts.append(str(start) if start == end else f"{start}-{end}")
        i += 1
    return ",".join(parts)


def spec_count(spec: str) -> int:
    total = 0
    for part in filter(None, spec.split(",")):
        a, _, b = part.partition("-")
        total += (int(b) - int(a) + 1) if b else 1
    return total

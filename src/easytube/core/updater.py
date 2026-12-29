"""Revisa si hay una versión nueva de yt-dlp en PyPI y arma el comando para actualizar.

La actualización usa pip del mismo Python que ejecuta EasyTube, así que solo
funciona cuando la app corre desde un entorno de Python (no desde un ejecutable
empaquetado con PyInstaller, que trae yt-dlp congelado adentro).
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from dataclasses import dataclass

PYPI_URL = "https://pypi.org/pypi/yt-dlp/json"
UPDATE_SPEC = "yt-dlp[default,deno]"


@dataclass
class UpdateInfo:
    installed: str
    latest: str

    @property
    def available(self) -> bool:
        return parse_version(self.latest) > parse_version(self.installed)


def parse_version(text: str) -> tuple[int, ...]:
    """'2026.08.19' y '2026.8.19' -> (2026, 8, 19). Las versiones nightly
    ('2026.08.19.232401') simplemente tienen un número más."""
    return tuple(int(n) for n in re.findall(r"\d+", text or "")) or (0,)


def installed_version() -> str:
    from yt_dlp.version import __version__
    return __version__


def fetch_latest_version(timeout: int = 10) -> str:
    """Consulta PyPI con la capa de red de yt-dlp (respeta proxys y certificados)."""
    import yt_dlp

    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "socket_timeout": timeout}) as ydl:
        with ydl.urlopen(PYPI_URL) as response:
            data = json.loads(response.read().decode("utf-8"))
    return data["info"]["version"]


def check_for_update() -> UpdateInfo:
    return UpdateInfo(installed=installed_version(), latest=fetch_latest_version())


def can_self_update() -> bool:
    return not getattr(sys, "frozen", False) and importlib.util.find_spec("pip") is not None


def update_command() -> tuple[str, list[str]]:
    """Programa y argumentos para QProcess: python -m pip install -U yt-dlp[default,deno]."""
    return sys.executable, ["-m", "pip", "install", "--upgrade", "--disable-pip-version-check",
                            UPDATE_SPEC]

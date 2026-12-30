"""Actualización de EasyTube empaquetado (AppImage / instalador de Windows).

La versión empaquetada trae yt-dlp congelado adentro, así que no puede
actualizarlo con pip. En su lugar, consulta la última Release del repositorio
de GitHub y, si es más nueva, descarga el archivo que corresponde a cómo está
instalada la app:

- AppImage           -> el .AppImage nuevo reemplaza al actual en el mismo lugar
- Windows instalado  -> se descarga el Setup.exe nuevo y se abre
- portables / código -> solo se ofrece abrir la página de la Release
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from easytube import GITHUB_REPO, __version__
from easytube.core.updater import parse_version

API_URL = "https://api.github.com/repos/{repo}/releases/latest"


class AppUpdateError(Exception):
    """Error ya traducido a un mensaje entendible."""


@dataclass
class Asset:
    name: str
    url: str
    size: int = 0
    sha256: str = ""  # GitHub publica la huella de cada archivo ("digest")


@dataclass
class AppRelease:
    version: str
    tag: str
    page_url: str
    notes: str = ""
    assets: list[Asset] = field(default_factory=list)

    def is_newer_than(self, current: str = __version__) -> bool:
        return parse_version(self.version) > parse_version(current)


def parse_release(data: dict) -> AppRelease:
    tag = data.get("tag_name") or ""
    assets = []
    for a in data.get("assets") or []:
        digest = a.get("digest") or ""
        assets.append(Asset(
            name=a.get("name", ""), url=a.get("browser_download_url", ""), size=a.get("size") or 0,
            sha256=digest.split(":", 1)[1] if digest.startswith("sha256:") else "",
        ))
    return AppRelease(version=tag.lstrip("vV"), tag=tag, page_url=data.get("html_url", ""),
                      notes=data.get("body") or "", assets=assets)


def _urlopen(url: str, timeout: int, extra_opts: dict | None = None):
    import yt_dlp  # su capa de red respeta proxys y certificados del sistema

    ydl = yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "socket_timeout": timeout}
                           | (extra_opts or {}))
    return ydl, ydl.urlopen(url)


def fetch_latest_release(repo: str = GITHUB_REPO, timeout: int = 15,
                         extra_opts: dict | None = None) -> AppRelease:
    url = API_URL.format(repo=repo)
    try:
        ydl, response = _urlopen(url, timeout, extra_opts)
        with ydl, response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise AppUpdateError(f"No se pudo consultar GitHub: {exc}") from exc
    return parse_release(data)


# ------------------------------------------------------------------ cómo está instalada
def install_kind() -> str:
    """'appimage', 'windows-installer', 'portable' o 'source' (corriendo con Python)."""
    if not getattr(sys, "frozen", False):
        return "source"
    if os.environ.get("APPIMAGE"):  # lo define el propio AppImage al arrancar
        return "appimage"
    if os.name == "nt" and any(Path(sys.executable).parent.glob("unins*.exe")):
        return "windows-installer"  # Inno Setup deja su desinstalador junto al .exe
    return "portable"


def pick_asset(release: AppRelease, kind: str) -> Asset | None:
    suffix = {"appimage": "-x86_64.AppImage", "windows-installer": "-Setup.exe"}.get(kind)
    if suffix is None:
        return None
    return next((a for a in release.assets if a.name.endswith(suffix)), None)


def can_install_automatically(kind: str) -> bool:
    return kind in ("appimage", "windows-installer")


# ------------------------------------------------------------------ descarga
def download_asset(asset: Asset, dest: Path, timeout: int = 30,
                   extra_opts: dict | None = None) -> Path:
    """Descarga a un archivo temporal junto a `dest`, verifica la huella SHA-256
    (si GitHub la publica) y solo entonces lo mueve a `dest`."""
    dest = Path(dest)
    tmp = dest.with_name(dest.name + ".descargando")
    sha = hashlib.sha256()
    try:
        ydl, response = _urlopen(asset.url, timeout, extra_opts)
        with ydl, response, open(tmp, "wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
                sha.update(chunk)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise AppUpdateError(f"No se pudo guardar la actualización en {dest.parent}: {exc}") from exc
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        raise AppUpdateError(f"Falló la descarga: {exc}") from exc

    if asset.sha256 and sha.hexdigest() != asset.sha256.lower():
        tmp.unlink(missing_ok=True)
        raise AppUpdateError("La descarga llegó dañada (la huella SHA-256 no coincide). Intenta de nuevo.")
    if os.name != "nt":
        tmp.chmod(0o755)
    os.replace(tmp, dest)  # en Linux se puede reemplazar el AppImage aunque esté abierto
    return dest


def appimage_path() -> Path | None:
    path = os.environ.get("APPIMAGE")
    return Path(path) if path else None

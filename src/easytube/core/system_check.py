"""Revisa que estén disponibles las herramientas que necesita yt-dlp."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import sysconfig
from dataclasses import dataclass, field
from pathlib import Path

from easytube.core.bundled import bundled_bin_dir

# En Windows, evita que ffmpeg/deno abran una ventana de consola al consultarlos
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


@dataclass
class Tool:
    name: str
    found: bool
    version: str = ""
    path: str = ""
    hint: str = ""  # cómo instalarlo si falta


@dataclass
class SystemStatus:
    tools: list[Tool] = field(default_factory=list)

    def get(self, name: str) -> Tool | None:
        return next((t for t in self.tools if t.name == name), None)

    @property
    def js_runtime_ok(self) -> bool:
        return any(t.found for t in self.tools if t.name in ("Deno", "Node.js"))

    @property
    def ready(self) -> bool:
        """Lo mínimo para descargar y convertir."""
        ffmpeg = self.get("FFmpeg")
        return bool(ffmpeg and ffmpeg.found) and self.js_runtime_ok


def _which(name: str, explicit: str = "") -> str | None:
    """Busca un ejecutable: ruta explícita > incluido en el ejecutable >
    carpeta del entorno virtual > PATH."""
    exe = name + (".exe" if os.name == "nt" else "")
    if explicit:
        p = Path(explicit)
        candidate = p / exe if p.is_dir() else p
        return str(candidate) if candidate.exists() else None
    bundled = bundled_bin_dir()  # solo existe cuando la app está empaquetada
    if bundled is not None and (bundled / exe).exists():
        return str(bundled / exe)
    if not getattr(sys, "frozen", False):
        in_venv = Path(sysconfig.get_path("scripts")) / exe
        if in_venv.exists():
            return str(in_venv)
    return shutil.which(name)


def _version(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10,
                             creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return ""
    first = (out.stdout or out.stderr).strip().splitlines()
    return first[0] if first else ""


def _check_exe(name: str, exe: str, version_args: list[str], hint: str, explicit: str = "") -> Tool:
    path = _which(exe, explicit)
    if not path:
        return Tool(name, False, hint=hint)
    return Tool(name, True, version=_version([path, *version_args]), path=path)


def _check_module(name: str, module: str, hint: str) -> Tool:
    if importlib.util.find_spec(module) is None:
        return Tool(name, False, hint=hint)
    try:
        from importlib.metadata import version
        dist = {"yt_dlp": "yt-dlp", "yt_dlp_ejs": "yt-dlp-ejs"}.get(module, module)
        return Tool(name, True, version=version(dist))
    except Exception:
        return Tool(name, True)


def get_system_status(ffmpeg_location: str = "") -> SystemStatus:
    win = os.name == "nt"
    ffmpeg_hint = ("Instálalo con: winget install Gyan.FFmpeg" if win
                   else "Instálalo con el gestor de paquetes (dnf/apt) o en un toolbox.")
    reinstall = ("Vuelve a instalar EasyTube." if getattr(sys, "frozen", False)
                 else "Reinstala con: pip install -e .")

    ffmpeg = _check_exe("FFmpeg", "ffmpeg", ["-version"], ffmpeg_hint, ffmpeg_location)
    if ffmpeg.version:
        # "ffmpeg version 7.1.1 Copyright ..." -> "7.1.1"
        parts = ffmpeg.version.split()
        ffmpeg.version = parts[2] if len(parts) > 2 else ffmpeg.version

    return SystemStatus(tools=[
        _check_module("yt-dlp", "yt_dlp", reinstall),
        _check_module("yt-dlp-ejs", "yt_dlp_ejs", reinstall),
        _check_module("mutagen", "mutagen", reinstall),
        ffmpeg,
        _check_exe("Deno", "deno", ["--version"], reinstall),
        _check_exe("Node.js", "node", ["--version"], "Opcional: respaldo si falta Deno."),
    ])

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
        p = Path(clean_path(explicit))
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


# ------------------------------------------------------------------ FFmpeg
def clean_path(text: str) -> str:
    """Limpia una ruta escrita o pegada: espacios, comillas, ~ y variables ($HOME, %USERPROFILE%)."""
    p = (text or "").strip()
    if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'":
        p = p[1:-1].strip()  # "Copiar como ruta" (Windows) y algunos gestores agregan comillas
    if not p:
        return ""
    return os.path.expandvars(os.path.expanduser(p))


def normalize_ffmpeg_location(text: str) -> str:
    """Ruta lista para yt-dlp (acepta la carpeta o el archivo de ffmpeg).
    Si se eligió ffprobe o ffplay por error, se usa su carpeta."""
    p = clean_path(text)
    if not p:
        return ""
    path = Path(p)
    if path.is_file() and path.name.lower().removesuffix(".exe") in ("ffprobe", "ffplay"):
        return str(path.parent)
    return str(path)


def _exe_name(name: str) -> str:
    return name + (".exe" if os.name == "nt" else "")


def _run_version(path: str, expected: str) -> tuple[bool, str, str]:
    """Ejecuta `programa -version`. Devuelve (funciona, versión, problema)."""
    try:
        out = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=15,
                             creationflags=_NO_WINDOW)
    except PermissionError:
        fix = f"Ábrela en una terminal y ejecuta: chmod +x '{path}'" if os.name != "nt" else ""
        return False, "", f"El archivo no tiene permiso de ejecución. {fix}".strip()
    except OSError as exc:
        return False, "", f"No se pudo ejecutar ({exc.strerror or exc})."
    except subprocess.SubprocessError:
        return False, "", "No respondió a tiempo."
    first = ((out.stdout or "").strip().splitlines() or [""])[0]
    if out.returncode != 0 or expected not in first:
        detail = ((out.stderr or out.stdout or "").strip().splitlines() or [""])[0][:160]
        return False, "", ("El archivo elegido no parece ser " + expected.split()[0]
                           + (f" o le faltan bibliotecas: {detail}" if detail else "."))
    parts = first.split()  # "ffmpeg version 7.1.1 Copyright ..." -> "7.1.1"
    return True, (parts[2] if len(parts) > 2 else first), ""


def check_ffmpeg(location: str = "") -> tuple[Tool, Tool]:
    """Revisa FFmpeg y ffprobe. Con una ruta configurada (carpeta o archivo) se usan
    esos; si no, los incluidos en la app o los del sistema. Solo cuentan como
    encontrados si de verdad se ejecutan."""
    win = os.name == "nt"
    install_hint = ("Instálalo con: winget install Gyan.FFmpeg" if win
                    else "Instálalo con el gestor de paquetes (sudo apt install ffmpeg).")
    loc = normalize_ffmpeg_location(location)

    if loc:
        base = Path(loc)
        if not base.exists():
            missing = f"La ruta configurada no existe: {loc}. Corrígela en Configuración → Avanzado."
            return Tool("FFmpeg", False, hint=missing), Tool("ffprobe", False, hint=missing)
        ffmpeg_path = base / _exe_name("ffmpeg") if base.is_dir() else base
        probe_path = ffmpeg_path.with_name(_exe_name("ffprobe"))
        if not ffmpeg_path.exists():
            hint = f"No hay un programa ffmpeg en la carpeta {loc}."
            return Tool("FFmpeg", False, hint=hint), Tool("ffprobe", probe_path.exists())
        ffmpeg_str, probe_str = str(ffmpeg_path), (str(probe_path) if probe_path.exists() else None)
        place = "en la misma carpeta que ffmpeg"
    else:
        ffmpeg_str, probe_str = _which("ffmpeg"), _which("ffprobe")
        if not ffmpeg_str:
            return Tool("FFmpeg", False, hint=install_hint), Tool("ffprobe", bool(probe_str))
        place = "en el sistema"

    ok, version, problem = _run_version(ffmpeg_str, "ffmpeg version")
    ffmpeg = Tool("FFmpeg", ok, version=version, path=ffmpeg_str, hint=problem)

    if not probe_str:
        probe = Tool("ffprobe", False, hint=f"Falta ffprobe {place}; viene junto con FFmpeg "
                                            "y se necesita para convertir audio.")
    else:
        p_ok, p_version, p_problem = _run_version(probe_str, "ffprobe version")
        probe = Tool("ffprobe", p_ok, version=p_version, path=probe_str, hint=p_problem)
    return ffmpeg, probe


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
    reinstall = ("Vuelve a instalar EasyTube." if getattr(sys, "frozen", False)
                 else "Reinstala con: pip install -e .")

    ffmpeg, ffprobe = check_ffmpeg(ffmpeg_location)

    return SystemStatus(tools=[
        _check_module("yt-dlp", "yt_dlp", reinstall),
        _check_module("yt-dlp-ejs", "yt_dlp_ejs", reinstall),
        _check_module("mutagen", "mutagen", reinstall),
        ffmpeg,
        ffprobe,
        _check_exe("Deno", "deno", ["--version"], reinstall),
        _check_exe("Node.js", "node", ["--version"], "Opcional: respaldo si falta Deno."),
    ])

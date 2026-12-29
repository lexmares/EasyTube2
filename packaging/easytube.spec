# -*- mode: python ; coding: utf-8 -*-
# Receta de PyInstaller para EasyTube. No se usa directamente:
# packaging/build.py la ejecuta y le indica dónde están FFmpeg y Deno
# mediante la variable de entorno EASYTUBE_TOOLS_DIR.

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

HERE = Path(SPECPATH)                 # packaging/
ROOT = HERE.parent                    # raíz del proyecto
TOOLS = Path(os.environ["EASYTUBE_TOOLS_DIR"])
WINDOWS = sys.platform == "win32"

# FFmpeg, ffprobe y Deno van a la carpeta interna bin/ (ver core/bundled.py)
binaries = [(str(p), "bin") for p in sorted(TOOLS.iterdir()) if p.is_file()]

# yt-dlp-ejs trae los scripts de JavaScript que resuelven los retos de YouTube
datas = collect_data_files("yt_dlp_ejs") + collect_data_files("certifi")
hiddenimports = collect_submodules("yt_dlp_ejs") + collect_submodules("easytube")

a = Analysis(
    [str(HERE / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="EasyTube",
    console=False,  # sin ventana de consola
    icon=str(HERE / "assets" / ("easytube.ico" if WINDOWS else "easytube.png")),
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, name="EasyTube", upx=False)

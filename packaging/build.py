"""Genera el ejecutable de EasyTube para el sistema donde se ejecuta.

    pip install -e ".[build]"
    python packaging/build.py

Pasos:
  1. Reúne FFmpeg, ffprobe y Deno en packaging/.cache/tools-<sistema>/
     - Deno: el que instala `pip install yt-dlp[deno]` en el entorno actual.
     - FFmpeg: descarga una compilación estática (BtbN/FFmpeg-Builds), una sola vez.
       También puedes usar la tuya con --ffmpeg-dir CARPETA.
  2. Ejecuta PyInstaller con packaging/easytube.spec -> dist/EasyTube/
  3. Empaqueta según el sistema:
     - Windows: instalador dist/EasyTube-<versión>-Setup.exe (si está Inno Setup)
                y versión portable dist/EasyTube-<versión>-windows-portable.zip
     - Linux:   dist/EasyTube-<versión>-x86_64.AppImage
                y versión portable dist/EasyTube-<versión>-linux-x86_64.tar.gz
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
CACHE = HERE / ".cache"

WINDOWS = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")
EXE = ".exe" if WINDOWS else ""

# Compilaciones "compartidas" y LGPL de FFmpeg:
# - compartidas: ffmpeg y ffprobe son ejecutables pequeños que usan las mismas
#   bibliotecas (libavcodec, libavformat…). En las estáticas, cada uno traía su
#   propia copia completa de todo.
# - LGPL: sin codificadores de video GPL (x264/x265), que EasyTube no usa porque
#   nunca recodifica video. Sí trae opus, mp3 (lame), aac, flac y mjpeg.
FFMPEG_URLS = {
    "win": "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-lgpl-shared.zip",
    "linux": "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-lgpl-shared.tar.xz",
}
APPIMAGETOOL_URL = ("https://github.com/AppImage/appimagetool/releases/download/continuous/"
                    "appimagetool-x86_64.AppImage")


def step(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def fail(msg: str) -> None:
    print(f"\nERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def app_version() -> str:
    sys.path.insert(0, str(ROOT / "src"))
    from easytube import __version__
    return __version__


def download(url: str, dest: Path) -> Path:
    if dest.exists():
        print(f"   (ya descargado) {dest.name}")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"   descargando {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url) as resp, open(tmp, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while chunk := resp.read(1 << 20):
            out.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r   {done * 100 // total:3d}%  ({done >> 20} de {total >> 20} MB)", end="", flush=True)
    print()
    tmp.replace(dest)
    return dest


def make_executable(path: Path) -> None:
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


# ------------------------------------------------------------------ herramientas
def find_deno() -> Path:
    try:
        import deno  # paquete de PyPI que instala yt-dlp[deno]
        path = Path(deno.find_deno_bin())
        if path.exists():
            return path
    except Exception:
        pass
    found = shutil.which("deno")
    if found:
        return Path(found)
    fail('No se encontró Deno. Instálalo en este entorno con: pip install -e ".[build]"')


def get_ffmpeg(tools: Path, ffmpeg_dir: str | None) -> None:
    names = [f"ffmpeg{EXE}", f"ffprobe{EXE}"]
    if ffmpeg_dir:
        for name in names:
            src = Path(ffmpeg_dir) / name
            if not src.exists():
                fail(f"No existe {src}")
            shutil.copy2(src, tools / name)
        return
    if all((tools / n).exists() for n in names):
        print("   FFmpeg ya está preparado")
        return

    key = "win" if WINDOWS else "linux"
    if not (WINDOWS or (LINUX and platform.machine() in ("x86_64", "AMD64"))):
        fail("Solo hay descarga automática de FFmpeg para Windows y Linux x86_64. Usa --ffmpeg-dir.")
    url = FFMPEG_URLS[key]
    archive = download(url, CACHE / url.rsplit("/", 1)[-1])
    print("   extrayendo ffmpeg, ffprobe y sus bibliotecas")
    extract_ffmpeg(archive, tools, names)
    for name in names:
        if not (tools / name).exists():
            fail(f"El archivo descargado no contenía {name}")
        make_executable(tools / name)


# Windows: avcodec-62.dll, swscale-9.dll…   Linux: libavcodec.so.62 (nombre de la biblioteca)
_LIB_PATTERN = re.compile(r"(\.dll$)|(^lib[\w.+-]+\.so\.\d+$)")


def extract_ffmpeg(archive: Path, tools: Path, names: list[str]) -> None:
    """Copia ffmpeg, ffprobe y las bibliotecas compartidas a la carpeta de herramientas.

    En Linux el archivo trae enlaces simbólicos (libavcodec.so.62 -> libavcodec.so.62.3.100):
    se copia el contenido real con el nombre que el programa busca (libavcodec.so.62).
    """
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as zf:
                zf.extractall(tmp)
        else:
            with tarfile.open(archive) as tf:
                tf.extractall(tmp, filter="data")
        for path in tmp.rglob("*"):
            if path.parent.name not in ("bin", "lib") or path.is_dir():
                continue
            if path.name in names or _LIB_PATTERN.search(path.name):
                shutil.copy2(path, tools / path.name, follow_symlinks=True)


def prepare_tools(ffmpeg_dir: str | None) -> Path:
    tools = CACHE / f"tools-{sys.platform}-lgpl-shared"
    tools.mkdir(parents=True, exist_ok=True)
    step("Preparando FFmpeg, ffprobe y Deno")
    get_ffmpeg(tools, ffmpeg_dir)
    deno = find_deno()
    shutil.copy2(deno, tools / f"deno{EXE}")
    make_executable(tools / f"deno{EXE}")
    files = sorted(tools.iterdir())
    for f in files:
        print(f"   {f.name:24s} {f.stat().st_size / 2**20:6.1f} MB")
    print(f"   {'total':24s} {sum(f.stat().st_size for f in files) / 2**20:6.1f} MB")
    return tools


# ------------------------------------------------------------------ PyInstaller
def run_pyinstaller(tools: Path) -> Path:
    step("Ejecutando PyInstaller")
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        fail('Falta PyInstaller. Instálalo con: pip install -e ".[build]"')
    env = os.environ | {"EASYTUBE_TOOLS_DIR": str(tools)}
    subprocess.run([sys.executable, "-m", "PyInstaller", str(HERE / "easytube.spec"),
                    "--noconfirm", "--clean", "--distpath", str(DIST), "--workpath", str(BUILD)],
                   check=True, env=env, cwd=ROOT)
    app_dir = DIST / "EasyTube"
    if not (app_dir / f"EasyTube{EXE}").exists():
        fail("PyInstaller terminó pero no generó EasyTube" + EXE)
    return app_dir


def size_report(app_dir: Path) -> None:
    """Muestra qué ocupa espacio dentro del ejecutable (para seguir recortando)."""
    step("Reporte de tamaño")
    files = [f for f in app_dir.rglob("*") if f.is_file() and not f.is_symlink()]
    groups: dict[str, int] = {}
    for f in files:
        rel = f.relative_to(app_dir).as_posix()
        if "/bin/" in f"/{rel}":
            key = "Herramientas (FFmpeg, Deno)"
        elif "PySide6" in rel or "/Qt" in rel or rel.split("/")[-1].startswith(("libQt", "Qt6", "libicu")):
            key = "Qt / PySide6"
        elif "yt_dlp" in rel:
            key = "yt-dlp"
        else:
            key = "Python y otras bibliotecas"
        groups[key] = groups.get(key, 0) + f.stat().st_size
    total = sum(groups.values())
    for key, size in sorted(groups.items(), key=lambda kv: -kv[1]):
        print(f"   {key:30s} {size / 2**20:7.1f} MB  ({size * 100 // max(total, 1)}%)")
    print(f"   {'TOTAL':30s} {total / 2**20:7.1f} MB")
    print("\n   Los 25 archivos más grandes:")
    for f in sorted(files, key=lambda f: -f.stat().st_size)[:25]:
        print(f"   {f.stat().st_size / 2**20:7.1f} MB  {f.relative_to(app_dir).as_posix()}")


def smoke_test(app_dir: Path) -> None:
    """Comprueba que el ejecutable arranca e importa todo (sin abrir ventana)."""
    step("Prueba rápida del ejecutable")
    report = BUILD / "smoke-test.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.unlink(missing_ok=True)
    cmd = [str(app_dir / f"EasyTube{EXE}")]
    env = os.environ | {"EASYTUBE_SMOKE_TEST": str(report)}
    if LINUX and shutil.which("xvfb-run"):
        # Pantalla virtual: prueba el plugin real de X11 (xcb), como en un escritorio
        cmd = ["xvfb-run", "-a", *cmd]
        env["QT_QPA_PLATFORM"] = "xcb"
    else:
        env["QT_QPA_PLATFORM"] = "offscreen"
    try:
        result = subprocess.run(cmd, env=env, timeout=120, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        fail("El ejecutable no terminó la prueba rápida en 120 s")
    print(report.read_text(encoding="utf-8").rstrip() if report.exists() else "(sin reporte)")
    if result.returncode != 0:
        print(result.stderr[-3000:], file=sys.stderr)
        fail(f"La prueba rápida falló (código {result.returncode})")


# ------------------------------------------------------------------ Windows
def find_iscc() -> str | None:
    found = shutil.which("iscc")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                 os.path.expandvars(r"%LOCALAPPDATA%\Programs")):
        if base:
            candidate = Path(base) / "Inno Setup 6" / "ISCC.exe"
            if candidate.exists():
                return str(candidate)
    return None


def package_windows(app_dir: Path, version: str) -> list[Path]:
    outputs = []
    step("Creando versión portable (.zip)")
    # make_archive devuelve la ruta real. No usar with_suffix(): los puntos de la
    # versión ("2.0.0") harían que Python tome ".0-windows-portable" como extensión.
    portable = shutil.make_archive(str(DIST / f"EasyTube-{version}-windows-portable"), "zip",
                                   root_dir=DIST, base_dir="EasyTube")
    outputs.append(Path(portable))

    step("Creando instalador con Inno Setup")
    iscc = find_iscc()
    if not iscc:
        print("   No se encontró Inno Setup 6: se omite el instalador.\n"
              "   Instálalo desde https://jrsoftware.org/isdl.php o con: winget install JRSoftware.InnoSetup")
        return outputs
    subprocess.run([iscc, f"/DAppVersion={version}", f"/DDistDir={app_dir}",
                    f"/DIconFile={HERE / 'assets' / 'easytube.ico'}", f"/O{DIST}",
                    str(HERE / "windows" / "easytube.iss")], check=True)
    outputs.append(DIST / f"EasyTube-{version}-Setup.exe")
    return outputs


# ------------------------------------------------------------------ Linux
def package_linux(app_dir: Path, version: str) -> list[Path]:
    outputs = []
    step("Creando versión portable (.tar.gz)")
    portable = shutil.make_archive(str(DIST / f"EasyTube-{version}-linux-x86_64"), "gztar",
                                   root_dir=DIST, base_dir="EasyTube")
    outputs.append(Path(portable))

    step("Creando AppImage")
    appdir = BUILD / "EasyTube.AppDir"
    shutil.rmtree(appdir, ignore_errors=True)
    shutil.copytree(app_dir, appdir / "usr" / "lib" / "easytube", symlinks=True)
    shutil.copy2(HERE / "linux" / "AppRun", appdir / "AppRun")
    make_executable(appdir / "AppRun")
    shutil.copy2(HERE / "linux" / "easytube.desktop", appdir / "easytube.desktop")
    shutil.copy2(HERE / "assets" / "easytube.png", appdir / "easytube.png")
    shutil.copy2(HERE / "assets" / "easytube.png", appdir / ".DirIcon")
    icons = appdir / "usr" / "share" / "icons" / "hicolor" / "512x512" / "apps"
    icons.mkdir(parents=True)
    shutil.copy2(HERE / "assets" / "easytube.png", icons / "easytube.png")
    apps = appdir / "usr" / "share" / "applications"
    apps.mkdir(parents=True)
    shutil.copy2(HERE / "linux" / "easytube.desktop", apps / "easytube.desktop")

    tool = download(APPIMAGETOOL_URL, CACHE / "appimagetool-x86_64.AppImage")
    make_executable(tool)
    out = DIST / f"EasyTube-{version}-x86_64.AppImage"
    # APPIMAGE_EXTRACT_AND_RUN: funciona aunque el sistema no tenga FUSE
    env = os.environ | {"ARCH": "x86_64", "APPIMAGE_EXTRACT_AND_RUN": "1"}
    subprocess.run([str(tool), "--no-appstream", str(appdir), str(out)], check=True, env=env)
    make_executable(out)
    outputs.append(out)
    return outputs


# ------------------------------------------------------------------ principal
def main() -> None:
    parser = argparse.ArgumentParser(description="Genera el ejecutable de EasyTube")
    parser.add_argument("--ffmpeg-dir", help="carpeta con ffmpeg y ffprobe propios (omite la descarga)")
    parser.add_argument("--skip-smoke-test", action="store_true", help="no probar el ejecutable al final")
    parser.add_argument("--skip-package", action="store_true",
                        help="solo generar dist/EasyTube (sin instalador ni AppImage)")
    args = parser.parse_args()

    if not (WINDOWS or LINUX):
        fail("Por ahora el build está preparado para Windows y Linux.")

    version = app_version()
    print(f"EasyTube {version} — build para {platform.system()} {platform.machine()}")
    tools = prepare_tools(args.ffmpeg_dir)
    app_dir = run_pyinstaller(tools)
    size_report(app_dir)
    if not args.skip_smoke_test:
        smoke_test(app_dir)

    outputs = [app_dir]
    if not args.skip_package:
        outputs += package_windows(app_dir, version) if WINDOWS else package_linux(app_dir, version)

    step("Listo")
    for path in outputs:
        if not path.exists():
            print(f"   (no se generó) {path.name}")
            continue
        size = (sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
                if path.is_dir() else path.stat().st_size)
        print(f"   {path.relative_to(ROOT)}  ({size >> 20} MB)")


if __name__ == "__main__":
    main()

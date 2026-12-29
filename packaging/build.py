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
import shutil
import stat
import subprocess
import sys
import tarfile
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

FFMPEG_URLS = {
    "win": "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
    "linux": "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz",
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

    print("   extrayendo ffmpeg y ffprobe")
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as zf:
            for member in zf.namelist():
                if member.endswith(tuple(f"/bin/{n}" for n in names)):
                    (tools / Path(member).name).write_bytes(zf.read(member))
    else:
        with tarfile.open(archive) as tf:
            for member in tf.getmembers():
                if member.name.endswith(tuple(f"/bin/{n}" for n in names)):
                    (tools / Path(member.name).name).write_bytes(tf.extractfile(member).read())
    for name in names:
        if not (tools / name).exists():
            fail(f"El archivo descargado no contenía {name}")
        make_executable(tools / name)


def prepare_tools(ffmpeg_dir: str | None) -> Path:
    tools = CACHE / f"tools-{sys.platform}"
    tools.mkdir(parents=True, exist_ok=True)
    step("Preparando FFmpeg, ffprobe y Deno")
    get_ffmpeg(tools, ffmpeg_dir)
    deno = find_deno()
    shutil.copy2(deno, tools / f"deno{EXE}")
    make_executable(tools / f"deno{EXE}")
    for f in sorted(tools.iterdir()):
        print(f"   {f.name:12s} {f.stat().st_size >> 20:4d} MB")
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


def smoke_test(app_dir: Path) -> None:
    """Comprueba que el ejecutable arranca e importa todo (sin abrir ventana)."""
    step("Prueba rápida del ejecutable")
    report = BUILD / "smoke-test.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.unlink(missing_ok=True)
    env = os.environ | {"QT_QPA_PLATFORM": "offscreen", "EASYTUBE_SMOKE_TEST": str(report)}
    try:
        result = subprocess.run([str(app_dir / f"EasyTube{EXE}")], env=env, timeout=120,
                                capture_output=True, text=True)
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

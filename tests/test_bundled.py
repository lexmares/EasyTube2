import os
import stat
import sys

import pytest

from easytube.core import bundled
from easytube.core.system_check import get_system_status


def _fake_tool(path, output):
    path.write_text(f"#!/bin/sh\necho '{output}'\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@pytest.mark.skipif(os.name == "nt", reason="scripts de shell de prueba")
def test_herramientas_incluidas_tienen_prioridad(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _fake_tool(bin_dir / "ffmpeg", "ffmpeg version 9.9-incluido Copyright")
    _fake_tool(bin_dir / "deno", "deno 9.9.9 (incluido)")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setenv("PATH", os.environ["PATH"])

    assert bundled.add_bundled_tools_to_path() == bin_dir
    assert os.environ["PATH"].split(os.pathsep)[0] == str(bin_dir)
    bundled.add_bundled_tools_to_path()  # llamarlo dos veces no duplica la ruta
    assert os.environ["PATH"].split(os.pathsep).count(str(bin_dir)) == 1

    status = get_system_status()
    assert status.get("FFmpeg").version == "9.9-incluido"
    assert status.get("Deno").path == str(bin_dir / "deno")


def test_sin_empaquetar_no_toca_el_path(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    before = os.environ["PATH"]
    assert bundled.add_bundled_tools_to_path() is None
    assert os.environ["PATH"] == before


def test_en_linux_agrega_las_bibliotecas_de_ffmpeg(tmp_path, monkeypatch):
    (tmp_path / "bin").mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
    bundled.add_bundled_tools_to_path()
    assert os.environ["LD_LIBRARY_PATH"] == str(tmp_path / "bin")


def test_entorno_limpio_para_reiniciar(tmp_path, monkeypatch):
    """Simula el entorno heredado del AppImage viejo (el error del reinicio tras actualizar)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    viejo = "/tmp/.mount_EasyTuAbC123/usr/lib/easytube/_internal"
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{viejo}/bin{os.pathsep}/usr/local/bin{os.pathsep}/usr/bin",
        "LD_LIBRARY_PATH": f"{bin_dir}{os.pathsep}{viejo}",
        "LD_LIBRARY_PATH_ORIG": "/opt/sistema/lib",
        "_PYI_ARCHIVE_FILE": f"{viejo}/../EasyTube",
        "_PYI_APPLICATION_HOME_DIR": viejo,
        "_PYI_PARENT_PROCESS_LEVEL": "1",
        "HOME": "/home/joselyn",
        "APPIMAGE": "/home/joselyn/EasyTube.AppImage",
    }
    clean = bundled.clean_child_environment(env)
    assert not any(k.startswith("_PYI_") for k in clean)
    assert clean["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert clean["LD_LIBRARY_PATH"] == "/opt/sistema/lib" and "LD_LIBRARY_PATH_ORIG" not in clean
    assert clean["PATH"].split(os.pathsep) == ["/usr/local/bin", "/usr/bin"]
    assert clean["HOME"] == "/home/joselyn"  # lo demás se conserva
    assert env["_PYI_APPLICATION_HOME_DIR"] == viejo  # el original no se modifica


def test_entorno_limpio_sin_bibliotecas_originales(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    clean = bundled.clean_child_environment({"PATH": "/usr/bin", "LD_LIBRARY_PATH": "/x/_internal"})
    assert "LD_LIBRARY_PATH" not in clean and clean["PATH"] == "/usr/bin"

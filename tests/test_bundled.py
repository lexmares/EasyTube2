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

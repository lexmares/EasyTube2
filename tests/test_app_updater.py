import hashlib
import sys

import pytest

from easytube.core import app_updater as au

RELEASE_JSON = {
    "tag_name": "v2.1.0",
    "html_url": "https://github.com/lexmares/EasyTube2/releases/tag/v2.1.0",
    "body": "Novedades",
    "assets": [
        {"name": "EasyTube-2.1.0-Setup.exe", "browser_download_url": "https://x/setup.exe",
         "size": 100, "digest": "sha256:abc"},
        {"name": "EasyTube-2.1.0-windows-portable.zip", "browser_download_url": "https://x/p.zip"},
        {"name": "EasyTube-2.1.0-x86_64.AppImage", "browser_download_url": "https://x/a.AppImage"},
        {"name": "EasyTube-2.1.0-linux-x86_64.tar.gz", "browser_download_url": "https://x/l.tgz"},
    ],
}


def test_leer_release_y_comparar_version():
    r = au.parse_release(RELEASE_JSON)
    assert r.version == "2.1.0" and r.tag == "v2.1.0"
    assert r.assets[0].sha256 == "abc" and r.assets[1].sha256 == ""
    assert r.is_newer_than("2.0.2")
    assert not r.is_newer_than("2.1.0")


def test_elegir_archivo_segun_la_instalacion():
    r = au.parse_release(RELEASE_JSON)
    assert au.pick_asset(r, "appimage").name.endswith(".AppImage")
    assert au.pick_asset(r, "windows-installer").name.endswith("-Setup.exe")
    assert au.pick_asset(r, "portable") is None
    assert au.can_install_automatically("appimage")
    assert not au.can_install_automatically("portable")


def test_tipo_de_instalacion(monkeypatch, tmp_path):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert au.install_kind() == "source"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("APPIMAGE", "/home/j/EasyTube.AppImage")
    assert au.install_kind() == "appimage"
    monkeypatch.delenv("APPIMAGE")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "EasyTube"))
    assert au.install_kind() == "portable"


def _local_asset(tmp_path, content: bytes, digest: str | None = None):
    src = tmp_path / "nuevo.bin"
    src.write_bytes(content)
    sha = hashlib.sha256(content).hexdigest() if digest is None else digest
    return au.Asset("EasyTube-x86_64.AppImage", src.as_uri(), len(content), sha)


def test_descarga_verificada_reemplaza_el_archivo(tmp_path):
    dest = tmp_path / "EasyTube.AppImage"
    dest.write_bytes(b"version vieja")
    asset = _local_asset(tmp_path, b"version nueva")
    au.download_asset(asset, dest, extra_opts={"enable_file_urls": True})
    assert dest.read_bytes() == b"version nueva"
    assert not (tmp_path / "EasyTube.AppImage.descargando").exists()


def test_descarga_danada_no_toca_el_original(tmp_path):
    dest = tmp_path / "EasyTube.AppImage"
    dest.write_bytes(b"version vieja")
    asset = _local_asset(tmp_path, b"version nueva", digest="0" * 64)
    with pytest.raises(au.AppUpdateError, match="SHA-256"):
        au.download_asset(asset, dest, extra_opts={"enable_file_urls": True})
    assert dest.read_bytes() == b"version vieja"
    assert not (tmp_path / "EasyTube.AppImage.descargando").exists()

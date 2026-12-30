"""Sube el número de versión de EasyTube en src/easytube/__init__.py y pyproject.toml.

    python packaging/bump_version.py patch     # 2.0.2 -> 2.0.3
    python packaging/bump_version.py minor     # 2.0.2 -> 2.1.0
    python packaging/bump_version.py major     # 2.0.2 -> 3.0.0
    python packaging/bump_version.py 2.4.0     # una versión exacta

Imprime la versión nueva (el flujo semanal de GitHub la usa para la etiqueta).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT = ROOT / "src" / "easytube" / "__init__.py"
PYPROJECT = ROOT / "pyproject.toml"

INIT_RE = re.compile(r'^__version__ = "(\d+)\.(\d+)\.(\d+)"$', re.MULTILINE)
PYPROJECT_RE = re.compile(r'^version = "\d+\.\d+\.\d+"$', re.MULTILINE)


def current_version() -> tuple[int, int, int]:
    match = INIT_RE.search(INIT.read_text(encoding="utf-8"))
    if not match:
        sys.exit(f"No se encontró __version__ en {INIT}")
    return tuple(int(n) for n in match.groups())


def next_version(current: tuple[int, int, int], part: str) -> str:
    major, minor, patch = current
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "major":
        return f"{major + 1}.0.0"
    if re.fullmatch(r"\d+\.\d+\.\d+", part):
        return part
    sys.exit("Uso: bump_version.py patch|minor|major|X.Y.Z")


def write_version(version: str) -> None:
    init = INIT.read_text(encoding="utf-8")
    INIT.write_text(INIT_RE.sub(f'__version__ = "{version}"', init, count=1), encoding="utf-8")
    pyproject = PYPROJECT.read_text(encoding="utf-8")
    if not PYPROJECT_RE.search(pyproject):
        sys.exit(f"No se encontró version = ... en {PYPROJECT}")
    PYPROJECT.write_text(PYPROJECT_RE.sub(f'version = "{version}"', pyproject, count=1), encoding="utf-8")


if __name__ == "__main__":
    new = next_version(current_version(), sys.argv[1] if len(sys.argv) > 1 else "patch")
    write_version(new)
    print(new)

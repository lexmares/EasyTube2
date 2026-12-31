"""Lanzar programas externos con un entorno limpio (ver core/bundled.py)."""

from __future__ import annotations

import os

from PySide6.QtCore import QProcess, QProcessEnvironment

from easytube.core.bundled import clean_child_environment, is_frozen


def start_detached(program: str, args: list[str] | None = None) -> bool:
    """Como QProcess.startDetached, pero sin heredar el entorno de PyInstaller."""
    proc = QProcess()
    proc.setProgram(program)
    proc.setArguments(args or [])
    if is_frozen():
        env = QProcessEnvironment()
        for key, value in clean_child_environment(dict(os.environ)).items():
            env.insert(key, value)
        proc.setProcessEnvironment(env)
    result = proc.startDetached()
    return bool(result[0] if isinstance(result, tuple) else result)

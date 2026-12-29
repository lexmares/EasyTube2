"""Punto de entrada para PyInstaller (necesita un script, no un módulo)."""

import sys

from easytube.gui.app import main

if __name__ == "__main__":
    sys.exit(main())

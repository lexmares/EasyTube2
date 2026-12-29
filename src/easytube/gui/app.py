import os
import sys

from PySide6.QtWidgets import QApplication

from easytube import APP_NAME, __version__
from easytube.core.bundled import add_bundled_tools_to_path
from easytube.core.config import load_settings
from easytube.gui.icon import app_icon
from easytube.gui.main_window import MainWindow
from easytube.gui.theme import apply_theme


def main() -> int:
    add_bundled_tools_to_path()  # FFmpeg y Deno incluidos en el ejecutable
    if os.environ.get("EASYTUBE_SMOKE_TEST"):
        from easytube.gui.smoke import run
        return run(os.environ["EASYTUBE_SMOKE_TEST"])
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("easytube")  # Wayland asocia ventana e ícono por este nombre
    app.setWindowIcon(app_icon())
    apply_theme(app)  # tema oscuro, igual en Windows y Linux

    window = MainWindow(load_settings())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

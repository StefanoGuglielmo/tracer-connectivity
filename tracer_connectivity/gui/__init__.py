"""Desktop application (PySide6)."""

import sys


def main():
    from PySide6.QtWidgets import QApplication

    from .. import APP_NAME
    from . import theme
    from .main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    theme.apply(app)
    window = MainWindow()
    window.show()
    return app.exec()

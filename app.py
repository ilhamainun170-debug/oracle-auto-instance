"""
PySide6 Desktop Application Entrypoint.
Launches the Oracle Cloud Auto Instance Creator GUI.
"""

import sys
from PySide6.QtWidgets import QApplication
from logger.log_manager import setup_logger
from gui.main_window import MainWindow


def main():
    setup_logger()
    app = QApplication(sys.argv)
    app.setApplicationName("Oracle Cloud Auto Instance Creator")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

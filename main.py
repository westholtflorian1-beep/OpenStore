"""OpenStore application entry point."""
import sys
from PySide6.QtWidgets import QApplication
from ui.window import OpenStoreWindow

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("OpenStore")
    app.setOrganizationName("OpenStore")
    window = OpenStoreWindow()
    window.show()
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())

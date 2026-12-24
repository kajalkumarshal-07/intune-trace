"""IntuneTrace – entry point."""
import os
import sys

# Allow running from anywhere
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication

from intune_trace.config import load_config
from intune_trace.ui.theme import apply_theme
from intune_trace.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("IntuneTrace")
    app.setOrganizationName("IntuneTrace")
    apply_theme(app)

    cfg = load_config()
    win = MainWindow(cfg)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

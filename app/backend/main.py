from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from app.backend.demo_bridge import DemoBridge


def main() -> int:
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Swiss Sentinel")
    app.setOrganizationName("Swiss Sentinel Prototype")

    engine = QQmlApplicationEngine()
    bridge = DemoBridge()
    engine.rootContext().setContextProperty("bridge", bridge)
    qml_path = Path(__file__).resolve().parents[1] / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

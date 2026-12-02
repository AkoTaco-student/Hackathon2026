"""TCS Intelligence Desk (Qt Quick / PySide6).

    python -m app.backend.main

Connects to the hub as the ``tcs-desk`` identity (mutual TLS + signed requests) and
renders consented evidence (WebP) through the C++ FFmpeg ``SentinelMedia`` QML module
when it is built (``video_backend/build_macos.sh``).
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from app.backend.hub_session import media_module_dir
from app.backend.live_bridge import DeskBridge
from core.config import get_settings


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("TCS Intelligence Desk")
    app.setOrganizationName("Swiss Sentinel Prototype")

    engine = QQmlApplicationEngine()
    settings = get_settings()
    media_dir = media_module_dir(settings)
    if media_dir:
        engine.addImportPath(str(media_dir))
        logging.info("SentinelMedia QML module: %s", media_dir)
    else:
        logging.warning("SentinelMedia module not built (%s); evidence media will show build instructions. "
                        "Run video_backend/build_macos.sh", settings.media_qml_import_path)
    bridge = DeskBridge()
    app.aboutToQuit.connect(bridge.shutdown)
    engine.rootContext().setContextProperty("bridge", bridge)
    qml_path = Path(__file__).resolve().parents[1] / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

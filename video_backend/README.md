# SentinelMedia: C++ FFmpeg evidence renderer

The GreenPulse/ShopPlayer FFmpeg pipeline packaged as the QML module `SentinelMedia` for the PySide6 dashboard.

```bash
video_backend/build_macos.sh               # -> build/qml/SentinelMedia (+ build/bin/sentinel-media-probe)
build/bin/sentinel-media-probe some.mp4    # headless decode/present check, prints JSON
```

Requirements: Qt ≥ 6.8 (Quick, Multimedia) **matching PySide6's Qt**, FFmpeg dev libs (libavformat/avcodec/avutil/swscale), CMake ≥ 3.21, pkg-config.

```qml
import QtMultimedia
import SentinelMedia
EvidenceView { anchors.fill: parent; source: "/path/to/evidence.mp4" }     // or .jxl / .png
```

If the dashboard shows *"The SentinelMedia QML module failed to load"*, PySide6 and the plugin use different Qt builds. Rebuild with the script; it detects Homebrew vs pip PySide6. Architecture and the fixes made while porting are in `../docs/VIDEO_BACKEND_CONTRACT.md`.

#!/usr/bin/env bash
# Build the SentinelMedia QML plugin for the Python that runs the dashboard.
#
#   video_backend/build_macos.sh            # uses ../.venv/bin/python if present
#   PYTHON=/path/to/python video_backend/build_macos.sh
#
# The plugin is loaded into the PySide6 process, so it must be built against
# the same Qt version that PySide6 uses:
#   * Homebrew PySide6 (brew install pyside)  -> builds against `brew --prefix qt`
#   * pip PySide6 wheel                       -> builds against a matching Qt SDK
#     (QT_SDK_DIR=/path/to/Qt/<ver>/macos, or auto-installed with aqtinstall into
#     ~/Qt) and points the runtime rpath at PySide6/Qt/lib.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
PYTHON="${PYTHON:-}"
if [[ -z "$PYTHON" ]]; then
  if [[ -x "$ROOT/.venv/bin/python" ]]; then PYTHON="$ROOT/.venv/bin/python"; else PYTHON="$(command -v python3)"; fi
fi
for tool in cmake pkg-config; do
  command -v "$tool" >/dev/null || { echo "Missing $tool (brew install cmake pkg-config)" >&2; exit 1; }
done
pkg-config --exists libavformat libavcodec libavutil libswscale || {
  echo "FFmpeg development libraries not found (brew install ffmpeg)" >&2; exit 1; }

read -r PYSIDE_DIR QT_VERSION < <("$PYTHON" - <<'PY'
import os, PySide6, PySide6.QtCore as c
print(os.path.dirname(PySide6.__file__), c.qVersion())
PY
)
echo "PySide6 at $PYSIDE_DIR (Qt $QT_VERSION) via $PYTHON"

CMAKE_ARGS=(-DCMAKE_BUILD_TYPE=Release)
if [[ -d "$PYSIDE_DIR/Qt/lib/QtCore.framework" ]]; then
  # pip wheel: build against a matching Qt SDK, run against PySide6's Qt.
  SDK="${QT_SDK_DIR:-$HOME/Qt/$QT_VERSION/macos}"
  if [[ ! -f "$SDK/lib/cmake/Qt6/Qt6Config.cmake" ]]; then
    echo "Qt $QT_VERSION SDK not found at $SDK - installing it with aqtinstall (one-time, ~1 GB)"
    "$PYTHON" -m pip install --quiet aqtinstall
    "$PYTHON" -m aqt install-qt mac desktop "$QT_VERSION" clang_64 -m qtmultimedia --outputdir "$HOME/Qt"
  fi
  CMAKE_ARGS+=(-DCMAKE_PREFIX_PATH="$SDK" -DSENTINEL_RUNTIME_QT_LIBDIR="$PYSIDE_DIR/Qt/lib")
else
  # Homebrew (or system) PySide6 linked against a system Qt.
  QT_PREFIX="${QT_PREFIX:-$(brew --prefix qt 2>/dev/null || true)}"
  [[ -n "$QT_PREFIX" ]] || { echo "Set QT_PREFIX to the Qt used by PySide6" >&2; exit 1; }
  CMAKE_ARGS+=(-DCMAKE_PREFIX_PATH="$QT_PREFIX")
fi

cmake -S "$HERE" -B "$HERE/build" "${CMAKE_ARGS[@]}"
cmake --build "$HERE/build" --parallel
echo
echo "Built QML module: $HERE/build/qml/SentinelMedia"
echo "Probe:            $HERE/build/bin/sentinel-media-probe <Users/akotaco/Power\ Market\ Analysis/greenpulse/core/cpp/forest.mkv> [15]"

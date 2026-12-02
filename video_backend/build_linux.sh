#!/usr/bin/env bash
# Linux build (system Qt 6.8+ that PySide6 also uses, or set CMAKE_PREFIX_PATH).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cmake -S "$HERE" -B "$HERE/build" -DCMAKE_BUILD_TYPE=Release ${CMAKE_PREFIX_PATH:+-DCMAKE_PREFIX_PATH="$CMAKE_PREFIX_PATH"} \
  ${SENTINEL_RUNTIME_QT_LIBDIR:+-DSENTINEL_RUNTIME_QT_LIBDIR="$SENTINEL_RUNTIME_QT_LIBDIR"}
cmake --build "$HERE/build" --parallel

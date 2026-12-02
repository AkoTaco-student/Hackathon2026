cmake_minimum_required(VERSION 3.21)

project(sentinel_media VERSION 1.0 LANGUAGES CXX)

# Swiss Sentinel evidence media backend
# -------------------------------------
# Builds the FFmpeg demux/decode/render pipeline (ported from the GreenPulse
# ShopPlayer) as a QML module "SentinelMedia" that the PySide6 dashboard
# imports, plus a headless probe tool.  Output: build/qml/SentinelMedia/
#
# The plugin must use the SAME Qt as the Python process that loads it.
# scripts in this folder pick the right Qt; see README.md.

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Qt6 6.8 REQUIRED COMPONENTS Core Gui Qml Quick Multimedia)
qt_standard_project_setup(REQUIRES 6.8)

find_package(PkgConfig REQUIRED)
set(SENTINEL_FFMPEG_ROOT "$ENV{FFMPEG_ROOT}" CACHE PATH "Optional FFmpeg prefix (contains lib/pkgconfig)")
if(SENTINEL_FFMPEG_ROOT AND EXISTS "${SENTINEL_FFMPEG_ROOT}/lib/pkgconfig")
    set(ENV{PKG_CONFIG_PATH} "${SENTINEL_FFMPEG_ROOT}/lib/pkgconfig:$ENV{PKG_CONFIG_PATH}")
endif()
pkg_check_modules(FFMPEG REQUIRED IMPORTED_TARGET libavformat libavcodec libavutil libswscale)

# When the plugin is loaded into a pip-installed PySide6, it must resolve Qt
# from PySide6's own Qt directory at runtime, not from the SDK it was built
# against.  build_macos.sh sets this automatically.
set(SENTINEL_RUNTIME_QT_LIBDIR "" CACHE PATH "Qt library directory used at runtime (PySide6/Qt/lib)")
if(SENTINEL_RUNTIME_QT_LIBDIR)
    set(CMAKE_SKIP_BUILD_RPATH ON)
    set(CMAKE_BUILD_WITH_INSTALL_RPATH ON)
    set(CMAKE_INSTALL_RPATH "${SENTINEL_RUNTIME_QT_LIBDIR}")
    message(STATUS "Runtime Qt library directory: ${SENTINEL_RUNTIME_QT_LIBDIR}")
endif()

# ---------------------------------------------------------------- media core
add_library(sentinel_media_core STATIC
    src/media/MediaTypes.hpp
    src/media/PacketQueue.hpp   src/media/PacketQueue.cpp
    src/media/Demuxer.hpp       src/media/Demuxer.cpp
    src/media/VideoDecoder.hpp  src/media/VideoDecoder.cpp
    src/media/VideoRenderer.hpp src/media/VideoRenderer.cpp
    src/media/MediaSession.hpp  src/media/MediaSession.cpp
)
set_target_properties(sentinel_media_core PROPERTIES POSITION_INDEPENDENT_CODE ON AUTOMOC ON)
target_include_directories(sentinel_media_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/src)
target_link_libraries(sentinel_media_core PUBLIC Qt6::Core Qt6::Gui Qt6::Multimedia PkgConfig::FFMPEG)

# ---------------------------------------------------------------- QML module
# Backing target == plugin target -> one self-contained loadable plugin library.
qt_add_qml_module(sentinelmediaplugin
    URI SentinelMedia
    VERSION 1.0
    PLUGIN_TARGET sentinelmediaplugin
    OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/qml/SentinelMedia
    SOURCES src/EvidencePlayer.hpp src/EvidencePlayer.cpp
    QML_FILES qml/EvidenceView.qml
    DEPENDENCIES QtQuick QtMultimedia
)
target_link_libraries(sentinelmediaplugin PRIVATE sentinel_media_core Qt6::Qml Qt6::Quick Qt6::Multimedia)

# ---------------------------------------------------------------- probe tool
qt_add_executable(sentinel-media-probe tools/sentinel_media_probe.cpp)
target_link_libraries(sentinel-media-probe PRIVATE sentinel_media_core)
set_target_properties(sentinel-media-probe PROPERTIES MACOSX_BUNDLE OFF
                      RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)

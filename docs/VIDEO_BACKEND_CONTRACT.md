# Video backend (`video_backend/`)

## What it is now
The FFmpeg playback pipeline from the GreenPulse ShopPlayer, packaged as a QML module:

| Class | Thread | Role |
|---|---|---|
| `Demuxer` | demux thread | `avformat` read, DTS-paced real-time packet push, loop or end-of-stream, stall watchdog |
| `PacketQueue` | shared | bounded queue with reset/abort/finish semantics |
| `VideoDecoder` | decode thread | `avcodec` decode, `swscale` to RGBA into a fixed pool of 12 QImages |
| `VideoRenderer` | GUI thread | jitter queue (8), local clock, late-frame drop, `QVideoSink::setVideoFrame` |
| `MediaSession` | GUI thread | owns the threads; open/play/stop/loop |
| `EvidencePlayer` (QML) | GUI thread | `source`, `videoSink`, `loops`, `autoPlay`, `status`, `codecName`, `positionSeconds`, `presentedFps` … |
| `EvidenceView.qml` | n/a | VideoOutput + EvidencePlayer + overlay |

The TCS Intelligence Desk loads `SentinelMedia` from `video_backend/build/qml` (`SENTINEL_MEDIA_QML_PATH`) and passes each decrypted, hash-verified member image to `EvidenceView.source`.

## Changes made while porting
* **Fixed:** `VideoDecoder::convertAndEmit` had an empty retry loop (`// ... existing pool search ...`). When all buffers were still referenced by the renderer/sink, the decode thread spun forever without re-scanning. This is now `acquireBuffer()`, which rescans the pool every 2 ms until a buffer is free or stop is requested.
* **Fixed:** `VideoDecoder::run` connected a lambda capturing stack locals by reference to `frameReady`. The connection outlived `run()`. Removed.
* Added `endOfStream` (non-looping playback), still-image draining, `avformat_find_stream_info` for local files, codec/duration/FPS info, and a `framePresented` signal for position/FPS.
* Removed the GreenPulse-specific parts (Statnett connectors, MetadataStore telemetry, Oslo clock, playlist logic).

## Build
`video_backend/build_macos.sh`, or `build_linux.sh`. The plugin must use the same Qt as PySide6 (see the script header).

## Evidence in v2: WebP stills
The Desk decrypts a consented member image with the `tcs-desk` key and passes the `.webp` file to `EvidenceView.source`.

* FFmpeg's demuxer opens it as `webp_pipe`, so `stillImage` mode is used: one packet is decoded, then the stream is drained.
* libavcodec's native WebP decoder handles both lossless (VP8L) and lossy (VP8) WebP.
* If the plugin is not built, the Desk falls back to Qt's image plugin (`Image { source: file://… }`).

JPEG XL / JPEG XS are no longer used. WebP is decodable everywhere: in browsers for the member, in FFmpeg and in Qt.

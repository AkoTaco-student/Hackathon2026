# C++ / FFmpeg / JPEG XS backend integration contract

This folder is intentionally left empty for the existing video-streaming C++ backend.

## Expected executable contract

The Python evidence packager expects an executable at:

```text
video_backend/bin/sentinel-jxs-encode
```

It invokes:

```bash
sentinel-jxs-encode \
  --input /path/to/input-video \
  --output /path/to/output.jxs \
  --target-bitrate-mbps 400 \
  --frame-rate 50
```

The executable must return exit code 0 only when the JPEG XS output is complete and valid. It must write to the exact output path and must never overwrite the source. Return a non-zero code and meaningful stderr on failure.

## Backend responsibilities

- Confirm that the selected FFmpeg build actually contains a suitable JPEG XS encoder/decoder; do not assume every FFmpeg package does.
- Define input pixel format, chroma subsampling, bit depth, frame rate and bitrate/profile explicitly.
- Measure startup latency, per-frame encode time, throughput, CPU and output bitrate.
- Record codec/version/profile/settings in a sidecar or manifest.
- Validate decodability with the matching decoder before the package is marked ready.
- Preserve the original recording locally and label the `.jxs` output as a derivative.

## Important scope boundary

JPEG XS is appropriate for low-latency image/video streams. Do not route packet captures, event metadata, audio samples or arbitrary telemetry through this executable.

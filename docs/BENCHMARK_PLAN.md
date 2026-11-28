# Compression and transport benchmark plan

The point of using different codecs is to measure a real system benefit, not to claim that a standard is automatically optimal. Benchmark representative evidence from the actual sensors and target laptop/server.

## Measure each lane separately

| Lane | Candidate | Measure |
|---|---|---|
| Metadata | JSON; optionally CBOR later | bytes/event, serialisation time, validation time |
| Text/logs | gzip vs Zstandard | ratio, CPU time, throughput, decompression time, exact round-trip equality |
| Screenshots | JPEG XL distance sweep | bytes, bpp, encode/decode latency, PSNR/SSIM, legibility of small text |
| Video | JPEG XS bitrate/profile sweep | output rate, first-frame latency, encode/decode latency, dropped frames, CPU, PSNR/SSIM or expert visual review |
| Event path | MQTT | event publish-to-ack latency, queue delay, duplicates, reconnect behaviour |
| Evidence path | HTTPS upload | upload time vs bytes, hash verification, retry/restart behaviour |
| Full path | end-to-end | time from local alert to correlated warning; do not include hosted-AI time in the critical path |

## Included scripts

- `scripts/benchmark_text.py`: compares gzip and Zstandard on one text/log file. It records encoded size, ratio, space saved and encode throughput.
- `scripts/benchmark_jpegxl.py`: runs `cjxl` over several distance values. If `djxl`, Pillow and NumPy are available, it decodes and computes PSNR. This does not replace SSIM or a human readability review.
- `scripts/benchmark_jpegxs.py`: calls your `sentinel-jxs-encode` backend at several bitrates and measures output bytes and encode time. It optionally uses `ffprobe` for source duration. It does not claim a quality score; add a decode/quality test using your chosen decoder.

## JPEG AI: optional research track, not MVP dependency

JPEG AI is an interesting learning-based image coding standard to evaluate in your Image and Video Coding course. It is not in the required pipeline because an interoperable encoder/decoder and target-hardware integration may be less straightforward than the `cjxl` still-image path and your JPEG XS C++ backend. Add it only as a measured comparison on selected screenshots or frames, never as a blocker to the hackathon demo.

## Suggested experiment table

For each codec setting, record:

- sample ID and source file SHA-256;
- codec name, implementation/version and full command-line settings;
- original and encoded bytes;
- encode/decode time and hardware/CPU;
- quality metric and human review notes;
- network transfer duration and retransmissions;
- whether the original was retained locally.

A smaller file is not automatically better if it increases encode latency, harms screenshot legibility, drops frames or makes incident evidence less useful.

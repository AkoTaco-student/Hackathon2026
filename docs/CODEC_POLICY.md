# Codec and evidence packaging policy

## The package format

Each event package has:

- `event.json`: UTF-8 JSON metadata, lossless and uncompressed.
- `manifest.json`: package ID, codec choices, sizes, hashes, evidence roles and original-retention state.
- `attachments/`: encoded derivatives only.

The package ZIP uses `ZIP_STORED` because each attachment is already compressed or is a codec bitstream. Recompressing JPEG XL/JPEG XS/Zstandard usually adds CPU cost without meaningful size savings.

## Text and logs

Use gzip for widest compatibility or Zstandard where both ends support it. Both are lossless. The current packager defaults to gzip so it works with Python's standard library. `--text-codec zstd` enables Zstandard when the `zstandard` package is installed. Compression ratio and sizes are recorded. Avoid compressing tiny text fragments where container overhead exceeds the savings.

Email note: MIME Base64/quoted-printable are transport encodings, not compression. Base64 expands data by about 4/3. This project does not use Base64 as a space-saving technique.

## Screenshots

Use `cjxl input.png output.jxl -d DISTANCE -e 7` through `core.compression.encode_jpegxl`. Distance is configurable; lower distance means higher fidelity and usually larger output. Test at least several values with real UI/text screenshots. JPEG XL may be lossy by default in this adapter; never replace the original evidence file. Keep its SHA-256 and local retention reference. If legibility or forensic value matters, add lossless JPEG XL or transmit original PNG separately under an explicit policy.

## Video

JPEG XS is intended for low-latency video/image-sequence use. The video adapter calls a future executable at `video_backend/bin/sentinel-jxs-encode`. Its CLI contract is documented in `video_backend/README.md`. The output is considered a low-latency preview derivative. Keep the source recording in the organisation's evidence store. Benchmark latency, rate, CPU and quality on actual target hardware.

JPEG XS is not a codec for numerical time series, arbitrary byte streams or firewall logs. Use CBOR/Protobuf plus lossless compression for structured telemetry.

## Integrity

SHA-256 is calculated for the original input and transmitted derivative. The hub verifies the derivative's hash after upload. A hash does not prove source authenticity; for stronger provenance, add signed manifests, trusted source timestamps and an authenticated collection agent.

## Standards and implementation references

Use these as the normative starting points when implementing or benchmarking the media adapters. Check the exact profile, encoder and decoder options supported by the selected toolchain; a standard does not guarantee that every command-line implementation supports every profile.

- **JPEG XL:** ISO/IEC 18181 family; overview and ecosystem information: https://jpeg.org/jpegxl/ and https://www.iso.org/standard/85066.html
- **JPEG XS:** ISO/IEC 21122 family; overview: https://jpeg.org/jpegxs/ and standard information: https://www.iso.org/standard/85247.html
- **JPEG XS over RTP:** RFC 9134, useful background if a later low-latency streaming backend transports JPEG XS frames over RTP: https://www.rfc-editor.org/rfc/rfc9134.html
- **Mosquitto broker configuration:** official documentation: https://mosquitto.org/documentation/

JPEG AI is deliberately **not** wired into this starter. It is a learning-based image compression standard and may be worth a separate research benchmark, but it is not the default screenshot path. For the hackathon, implement and benchmark JPEG XL first, then JPEG XS through the separate C++ video-backend contract. Avoid spending time integrating three image codecs before demonstrating that evidence compression actually helps the use case.

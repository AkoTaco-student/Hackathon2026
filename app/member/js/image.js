// Image preparation in the browser, before anything is encrypted or sent.
//
// 1. Decode with EXIF orientation applied, redraw on a canvas -> all metadata (GPS, device, time) is dropped.
// 2. Classify on the original pixels: QR code found (BarcodeDetector when available) or text/screenshot-like
//    -> LOSSLESS WebP (QR modules and small text must survive); otherwise a photo -> LOSSY WebP q80.
// 3. Encode with libwebp compiled to WebAssembly (vendored @jsquash/webp, see scripts/fetch_vendor.sh).
//    Fallbacks: canvas WebP for lossy, PNG for lossless (browsers' canvas WebP cannot do true lossless).
// Mirrors simulation/webp.py so scripted submissions follow the same policy.

const MAX_TEXT_SIDE = 1600;
const MAX_PHOTO_SIDE = 1280;
let wasmEncoder; // undefined = not tried, null = unavailable

async function loadEncoder() {
  if (wasmEncoder !== undefined) return wasmEncoder;
  try {
    const mod = await import("./vendor/jsquash-webp/encode.js");
    wasmEncoder = mod.default || mod.encode;
  } catch (err) {
    console.info("WASM WebP encoder not available, using canvas fallback", err?.message);
    wasmEncoder = null;
  }
  return wasmEncoder;
}

async function decode(file) {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      return img;
    } finally { URL.revokeObjectURL(url); }
  }
}

function canvasFor(source, maxSide) {
  const w0 = source.width, h0 = source.height;
  const scale = Math.min(1, maxSide / Math.max(w0, h0));
  const w = Math.max(1, Math.round(w0 * scale)), h = Math.max(1, Math.round(h0 * scale));
  const canvas = document.createElement("canvas");
  canvas.width = w; canvas.height = h;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.imageSmoothingQuality = "high";
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(source, 0, 0, w, h);
  return { canvas, ctx, w, h };
}

export function classifyPixels(data, w, h) {
  // Same metric as simulation/webp.py: few distinct colours + many flat neighbours => text/screenshot/QR.
  const colours = new Set();
  let flat = 0, pairs = 0;
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      colours.add(((data[i] >> 3) << 10) | ((data[i + 1] >> 3) << 5) | (data[i + 2] >> 3));
      if (x > 0) {
        const j = i - 4;
        pairs++;
        if (Math.abs(data[i] - data[j]) + Math.abs(data[i + 1] - data[j + 1]) + Math.abs(data[i + 2] - data[j + 2]) < 6) flat++;
      }
    }
  }
  const flatRatio = flat / Math.max(1, pairs);
  return { kind: colours.size < 2500 && flatRatio > 0.55 ? "text" : "photo", colours: colours.size, flat_ratio: +flatRatio.toFixed(3) };
}

async function detectQr(source) {
  if (!("BarcodeDetector" in window)) return null; // unknown: classifier still sends QR-like images lossless
  try {
    const detector = new window.BarcodeDetector({ formats: ["qr_code"] });
    const codes = await detector.detect(source);
    return codes.length > 0;
  } catch { return null; }
}

function toBlob(canvas, type, quality) {
  return new Promise((resolve) => canvas.toBlob(resolve, type, quality));
}

export async function prepareImage(file) {
  const source = await decode(file);
  const original = { width: source.width, height: source.height, bytes: file.size, type: file.type || "unknown" };
  const probe = canvasFor(source, 256);
  const metrics = classifyPixels(probe.ctx.getImageData(0, 0, probe.w, probe.h).data, probe.w, probe.h);
  const qr = await detectQr(source);
  const reason = qr ? "qr" : metrics.kind;
  const lossless = reason === "qr" || reason === "text";
  const { canvas, ctx, w, h } = canvasFor(source, lossless ? MAX_TEXT_SIDE : MAX_PHOTO_SIDE);
  if (source.close) source.close();

  let bytes, codec = "image/webp", encoder;
  const encode = await loadEncoder();
  if (encode) {
    const imageData = ctx.getImageData(0, 0, w, h);
    const options = lossless ? { lossless: 1, quality: 75, method: 4, exact: 1 } : { quality: 80, method: 4 };
    bytes = new Uint8Array(await encode(imageData, options));
    encoder = "libwebp-wasm";
  } else if (!lossless) {
    const blob = await toBlob(canvas, "image/webp", 0.8);
    if (blob && blob.type === "image/webp") { bytes = new Uint8Array(await blob.arrayBuffer()); encoder = "canvas-webp"; }
  }
  if (!bytes) {
    // Lossless fallback without the WASM encoder: PNG keeps every pixel (QR modules, small text).
    const blob = await toBlob(canvas, "image/png");
    bytes = new Uint8Array(await blob.arrayBuffer());
    codec = "image/png"; encoder = "canvas-png";
  }
  const previewUrl = URL.createObjectURL(new Blob([bytes], { type: codec }));
  return {
    bytes, previewUrl,
    meta: { codec, mode: lossless ? "lossless" : "lossy", width: w, height: h, bytes: bytes.length,
            classifier: { reason, qr_detected: qr, ...metrics }, encoder, original },
  };
}

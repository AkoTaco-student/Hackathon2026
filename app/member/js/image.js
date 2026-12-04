// Image preparation in the browser, before anything is encrypted or sent.
//
// Two copies with two different goals (simulation/webp.py mirrors this policy):
//
//  * ANALYSIS copy - read by OCR / QR on the hub, decrypted in memory only, never stored.
//    Goal: legibility. Up to 2800 px on the long side (small print on an A4 letter needs it).
//    Screenshots, QR codes and documents -> LOSSLESS WebP; camera photos -> WebP q92 (near-lossless).
//  * EVIDENCE copy - only with consent, encrypted to the TCS Desk key and stored for N days.
//    Goal: size. Up to 1600 px; screenshots/QR lossless, photos lossy q80.
//
// Both are re-rendered on a canvas, so EXIF (GPS, device, time) never leaves the device.
// QR detection (BarcodeDetector) and the classifier run on the original pixels.
// Encoder: libwebp compiled to WebAssembly (vendored @jsquash/webp, scripts/fetch_vendor.sh);
// fallbacks: canvas WebP for lossy, PNG for lossless (canvas cannot write lossless WebP).

export const POLICY = {
  analysis: { maxSide: 2800, lossyQuality: 92, maxLosslessBytes: 2.5e6 },
  evidence: { maxSide: 1600, lossyQuality: 80, maxLosslessBytes: 1.2e6 },
};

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

async function encodeCopy(source, lossless, spec) {
  const { canvas, ctx, w, h } = canvasFor(source, spec.maxSide);
  let bytes, codec = "image/webp", encoder;
  const encode = await loadEncoder();
  if (encode) {
    const imageData = ctx.getImageData(0, 0, w, h);
    const options = lossless ? { lossless: 1, quality: 75, method: 4, exact: 1 } : { quality: spec.lossyQuality, method: 4 };
    bytes = new Uint8Array(await encode(imageData, options));
    encoder = "libwebp-wasm";
  } else if (!lossless) {
    const blob = await toBlob(canvas, "image/webp", spec.lossyQuality / 100);
    if (blob && blob.type === "image/webp") { bytes = new Uint8Array(await blob.arrayBuffer()); encoder = "canvas-webp"; }
  }
  if (!bytes) {
    // Lossless fallback without the WASM encoder: PNG keeps every pixel (QR modules, small text).
    const blob = await toBlob(canvas, "image/png");
    bytes = new Uint8Array(await blob.arrayBuffer());
    codec = "image/png"; encoder = "canvas-png";
    if (bytes.length > spec.maxLosslessBytes) {
      // a busy image as PNG gets huge: near-lossless WebP keeps text sharp at a fraction of the size
      const webp = await toBlob(canvas, "image/webp", 0.95);
      if (webp && webp.type === "image/webp") {
        bytes = new Uint8Array(await webp.arrayBuffer()); codec = "image/webp"; encoder = "canvas-webp-q95";
        return { bytes, meta: { codec, mode: "near-lossless", width: w, height: h, bytes: bytes.length, encoder } };
      }
    }
  }
  return { bytes, meta: { codec, mode: lossless ? "lossless" : "lossy", width: w, height: h, bytes: bytes.length, encoder } };
}

export async function prepareImage(file, { withEvidence = true } = {}) {
  const source = await decode(file);
  const original = { width: source.width, height: source.height, bytes: file.size, type: file.type || "unknown" };
  const probe = canvasFor(source, 256);
  const metrics = classifyPixels(probe.ctx.getImageData(0, 0, probe.w, probe.h).data, probe.w, probe.h);
  const qr = await detectQr(source);
  // Camera files (JPEG/HEIC) are photos even when the page in them looks flat; screenshots are PNG.
  const cameraFile = /jpe?g|heic|heif/i.test(file.type || file.name || "");
  const reason = qr ? "qr" : (cameraFile ? "photo" : metrics.kind);
  const lossless = reason === "qr" || reason === "text";
  const classifier = { reason, qr_detected: qr, ...metrics };

  // Analysis copy: lossless for screenshots / QR; photos (incl. photos of letters) near-lossless q92.
  const analysis = await encodeCopy(source, lossless, POLICY.analysis);
  // Evidence copy: only encoded when the member may consent; smaller, as it is stored.
  const evidence = withEvidence ? await encodeCopy(source, lossless, POLICY.evidence) : null;
  if (source.close) source.close();

  const shown = evidence || analysis;
  const previewUrl = URL.createObjectURL(new Blob([shown.bytes], { type: shown.meta.codec }));
  return {
    bytes: analysis.bytes, previewUrl,
    meta: { ...analysis.meta, purpose: "analysis", classifier, original },
    evidence: evidence ? { bytes: evidence.bytes, meta: { ...evidence.meta, purpose: "evidence", classifier } } : null,
  };
}

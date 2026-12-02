#!/usr/bin/env bash
# Vendor the libwebp WebAssembly encoder (@jsquash/webp) into the member web app.
# Run once with network access; the files are served by the hub (no CDN at runtime,
# so the strict Content-Security-Policy stays 'self').
#   scripts/fetch_vendor.sh
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="app/member/js/vendor"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
command -v npm >/dev/null || { echo "npm is required (brew install node)" >&2; exit 1; }
( cd "$TMP" && npm pack --silent @jsquash/webp@1 wasm-feature-detect@1 >/dev/null )
mkdir -p "$TMP/webp" "$TMP/wfd"
tar -xzf "$TMP"/jsquash-webp-*.tgz -C "$TMP/webp"
tar -xzf "$TMP"/wasm-feature-detect-*.tgz -C "$TMP/wfd"
rm -rf "$DEST/jsquash-webp" "$DEST/wasm-feature-detect"
mkdir -p "$DEST/jsquash-webp" "$DEST/wasm-feature-detect"
cp -R "$TMP/webp/package/." "$DEST/jsquash-webp/"
cp "$TMP/wfd/package/dist/esm/index.js" "$DEST/wasm-feature-detect/index.js"
# Rewrite the bare module specifier so the browser can load it without an import map.
find "$DEST/jsquash-webp" -name '*.js' -print0 | xargs -0 sed -i.bak "s#from 'wasm-feature-detect'#from '../wasm-feature-detect/index.js'#g; s#from \"wasm-feature-detect\"#from \"../wasm-feature-detect/index.js\"#g"
find "$DEST" -name '*.bak' -delete
rm -rf "$DEST/jsquash-webp/node_modules"
echo "Vendored: $(ls "$DEST/jsquash-webp" | tr '\n' ' ')"
grep -l "wasm-feature-detect" -r "$DEST/jsquash-webp" --include=*.js | sed 's/^/  rewired import in /'

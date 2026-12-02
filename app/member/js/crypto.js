// SSEV1 envelope encryption in the browser (WebCrypto), byte-compatible with
// encryption/evidence_crypto.py:
//   "SSEV1\n" | uint32 BE header length | header JSON | AES-256-GCM(ciphertext||tag)
// Content key: random AES-256. Per recipient: ephemeral ECDH P-256, HKDF-SHA256
// (salt = ephemeral public key, info = "swiss-sentinel-evidence-v1|" + cn),
// AES-256-GCM wrap of the content key with AAD = cn. The header is the AAD of
// the content encryption, so the recipient list and hashes cannot be altered.

const subtle = globalThis.crypto.subtle;
const enc = new TextEncoder();
const dec = new TextDecoder();
const MAGIC = enc.encode("SSEV1\n");
const CONTEXT = "swiss-sentinel-evidence-v1";

export function b64(bytes) {
  const u8 = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let s = "";
  for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode(...u8.subarray(i, i + 0x8000));
  return btoa(s);
}

export function unb64(text) {
  const s = atob(text);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

export async function sha256Hex(bytes) {
  const digest = new Uint8Array(await subtle.digest("SHA-256", bytes));
  return Array.from(digest, (b) => b.toString(16).padStart(2, "0")).join("");
}

function canonical(value) {
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  if (value && typeof value === "object") {
    return "{" + Object.keys(value).sort().map((k) => JSON.stringify(k) + ":" + canonical(value[k])).join(",") + "}";
  }
  return JSON.stringify(value);
}

async function kek(sharedBits, epkRaw, cn) {
  const base = await subtle.importKey("raw", sharedBits, "HKDF", false, ["deriveBits"]);
  const bits = await subtle.deriveBits(
    { name: "HKDF", hash: "SHA-256", salt: epkRaw, info: enc.encode(CONTEXT + "|" + cn) }, base, 256);
  return subtle.importKey("raw", bits, "AES-GCM", false, ["encrypt", "decrypt"]);
}

export async function importRecipient(cn, rawB64) {
  const key = await subtle.importKey("raw", unb64(rawB64), { name: "ECDH", namedCurve: "P-256" }, false, []);
  return { cn, key };
}

/** Encrypt bytes to recipients [{cn, key: CryptoKey(ECDH P-256 public)}]. Returns Uint8Array container. */
export async function seal(plaintext, recipients, mediaType = "application/octet-stream") {
  const contentKeyRaw = globalThis.crypto.getRandomValues(new Uint8Array(32));
  const contentKey = await subtle.importKey("raw", contentKeyRaw, "AES-GCM", false, ["encrypt"]);
  const contentNonce = globalThis.crypto.getRandomValues(new Uint8Array(12));
  const wraps = [];
  for (const r of recipients) {
    const eph = await subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, true, ["deriveBits"]);
    const epkRaw = new Uint8Array(await subtle.exportKey("raw", eph.publicKey));
    const shared = await subtle.deriveBits({ name: "ECDH", public: r.key }, eph.privateKey, 256);
    const wrapKey = await kek(shared, epkRaw, r.cn);
    const wrapNonce = globalThis.crypto.getRandomValues(new Uint8Array(12));
    const wrapped = await subtle.encrypt({ name: "AES-GCM", iv: wrapNonce, additionalData: enc.encode(r.cn) }, wrapKey, contentKeyRaw);
    wraps.push({ cn: r.cn, curve: "secp256r1", epk: b64(epkRaw), nonce: b64(wrapNonce), wrapped_key: b64(wrapped) });
  }
  const header = {
    v: 1, alg: "A256GCM", key_wrap: "ECDH-ES+HKDF-SHA256+A256GCM", nonce: b64(contentNonce),
    media_type: mediaType, plaintext_sha256: await sha256Hex(plaintext), plaintext_size: plaintext.length,
    recipients: wraps,
  };
  const headerBytes = enc.encode(canonical(header));
  const ct = new Uint8Array(await subtle.encrypt({ name: "AES-GCM", iv: contentNonce, additionalData: headerBytes }, contentKey, plaintext));
  const out = new Uint8Array(MAGIC.length + 4 + headerBytes.length + ct.length);
  out.set(MAGIC, 0);
  new DataView(out.buffer).setUint32(MAGIC.length, headerBytes.length, false);
  out.set(headerBytes, MAGIC.length + 4);
  out.set(ct, MAGIC.length + 4 + headerBytes.length);
  return out;
}

/** Decrypt a container addressed to `cn` with an ECDH private CryptoKey. */
export async function open(container, cn, privateKey) {
  for (let i = 0; i < MAGIC.length; i++) if (container[i] !== MAGIC[i]) throw new Error("not an SSEV1 container");
  const len = new DataView(container.buffer, container.byteOffset).getUint32(MAGIC.length, false);
  const headerBytes = container.subarray(MAGIC.length + 4, MAGIC.length + 4 + len);
  const header = JSON.parse(dec.decode(headerBytes));
  const wrap = header.recipients.find((r) => r.cn === cn);
  if (!wrap) throw new Error("not a recipient");
  const epkRaw = unb64(wrap.epk);
  const epk = await subtle.importKey("raw", epkRaw, { name: "ECDH", namedCurve: "P-256" }, false, []);
  const shared = await subtle.deriveBits({ name: "ECDH", public: epk }, privateKey, 256);
  const wrapKey = await kek(shared, epkRaw, cn);
  const contentKeyRaw = await subtle.decrypt({ name: "AES-GCM", iv: unb64(wrap.nonce), additionalData: enc.encode(cn) }, wrapKey, unb64(wrap.wrapped_key));
  const contentKey = await subtle.importKey("raw", contentKeyRaw, "AES-GCM", false, ["decrypt"]);
  const plaintext = new Uint8Array(await subtle.decrypt(
    { name: "AES-GCM", iv: unb64(header.nonce), additionalData: headerBytes }, contentKey, container.subarray(MAGIC.length + 4 + len)));
  if ((await sha256Hex(plaintext)) !== header.plaintext_sha256) throw new Error("plaintext hash mismatch");
  return { plaintext, header };
}

/** Per-session key pair: replies from the hub are encrypted to this key. */
export async function sessionKeyPair() {
  const pair = await subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, false, ["deriveBits"]);
  const raw = new Uint8Array(await subtle.exportKey("raw", pair.publicKey));
  return { privateKey: pair.privateKey, publicRawB64: b64(raw) };
}

export async function sealJson(obj, recipients) {
  return seal(enc.encode(JSON.stringify(obj)), recipients, "application/json");
}

export async function openJson(containerB64, cn, privateKey) {
  const { plaintext } = await open(unb64(containerB64), cn, privateKey);
  return JSON.parse(dec.decode(plaintext));
}

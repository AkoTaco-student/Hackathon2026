"""The browser's WebCrypto envelope (app/member/js/crypto.js) and the Python one are byte-compatible."""
from __future__ import annotations

import base64
import json
import shutil
import subprocess

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from core.config import ROOT
from encryption.evidence_crypto import Recipient, decrypt_with_key, encrypt_bytes, public_key_raw_b64

NODE = shutil.which("node")


def _node_problem() -> str | None:
    """None if node can run; otherwise why not (missing, or the binary itself crashes, e.g. a broken Homebrew link)."""
    if NODE is None:
        return "node not installed"
    try:
        probe = subprocess.run([NODE, "--version"], capture_output=True, text=True, timeout=10)
    except OSError as exc:
        return f"node cannot start: {exc}"
    if probe.returncode != 0:
        return f"node at {NODE} is broken (exit {probe.returncode}): {(probe.stderr or probe.stdout).strip()[:300]}"
    return None


NODE_PROBLEM = _node_problem()
pytestmark = pytest.mark.skipif(NODE_PROBLEM is not None, reason=NODE_PROBLEM or "")

SCRIPT = """
import * as c from %s;
const input = JSON.parse(process.argv[1]);
const pair = await c.sessionKeyPair();
const hub = await c.importRecipient("sentinel-hub", input.hub_raw);
const sealed = c.b64(await c.sealJson({hello: "from the browser", n: 42}, [hub]));
process.stdout.write(JSON.stringify({sealed, member_raw: pair.publicRawB64}));
"""


def run_node(code: str, payload: dict) -> dict:
    out = subprocess.run([NODE, "--input-type=module", "-e", code, json.dumps(payload)], capture_output=True, text=True,
                         timeout=30)
    if out.returncode != 0:
        pytest.fail(f"node exited with {out.returncode}\n--- stderr ---\n{out.stderr[-2000:]}", pytrace=False)
    return json.loads(out.stdout)


def test_browser_to_python():
    hub_key = ec.generate_private_key(ec.SECP256R1())
    module = json.dumps((ROOT / "app" / "member" / "js" / "crypto.js").as_uri())
    result = run_node(SCRIPT % module, {"hub_raw": public_key_raw_b64(hub_key.public_key())})
    plaintext, header = decrypt_with_key(base64.b64decode(result["sealed"]), "sentinel-hub", hub_key)
    assert json.loads(plaintext) == {"hello": "from the browser", "n": 42}
    assert header["recipients"][0]["cn"] == "sentinel-hub"


def test_python_to_browser():
    module = json.dumps((ROOT / "app" / "member" / "js" / "crypto.js").as_uri())
    code = """
import * as c from %s;
const subtle = globalThis.crypto.subtle;
const pair = await subtle.generateKey({name: "ECDH", namedCurve: "P-256"}, true, ["deriveBits"]);
const raw = c.b64(new Uint8Array(await subtle.exportKey("raw", pair.publicKey)));
const jwk = await subtle.exportKey("jwk", pair.privateKey);
process.stdout.write(JSON.stringify({raw, jwk}));
""" % module
    keys = run_node(code, {})
    sealed = base64.b64encode(encrypt_bytes(b'{"type":"assessment","risk":91}', [Recipient.from_raw_p256("member-session", keys["raw"])],
                                            "application/json")).decode()
    opener = """
import * as c from %s;
const input = JSON.parse(process.argv[1]);
const key = await globalThis.crypto.subtle.importKey("jwk", input.jwk, {name: "ECDH", namedCurve: "P-256"}, false, ["deriveBits"]);
process.stdout.write(JSON.stringify(await c.openJson(input.sealed, "member-session", key)));
""" % module
    assert run_node(opener, {"jwk": keys["jwk"], "sealed": sealed}) == {"type": "assessment", "risk": 91}

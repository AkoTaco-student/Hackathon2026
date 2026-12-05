#!/usr/bin/env python3
"""Swiss Sentinel model server: Apertus 8B Instruct + the TCS fine-tune (LoRA adapter), on your Mac or a cloud GPU.

It speaks the OpenAI chat-completions protocol, so the hub talks to it like to any model API — but it runs on
your own machine: no message ever leaves the TCS side. Two model names are served from ONE copy of the weights:

  sentinel-threat   base + TCS adapter   -> first risk assessment of a member report
  apertus-8b        base, adapter off    -> member questions, case analyst, campaign investigator

    python scripts/serve_model.py                       # ./apertus-8b + ./models/sentinel-threat-lora, port 8090
    python scripts/serve_model.py --base /path/apertus-8b --adapter ~/Downloads/archive --port 8090
    python scripts/serve_model.py --host 0.0.0.0 --token SECRET   # cloud GPU; set AI_SERVER_URL / AI_SERVER_TOKEN in the hub's .env

Device: CUDA (bfloat16) if present, else Apple Silicon (MPS, bfloat16), else CPU (slow).
Requests are answered one at a time (one model in memory). /v1/models lists both names; /health shows the state.
On a CUDA machine vLLM is a faster alternative with the same API (see docs/DEMO_RUNBOOK.md).
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import os
import threading
import time
import uuid
from pathlib import Path

LOG = logging.getLogger("sentinel.model")
ROOT = Path(__file__).resolve().parents[1]
THREAT, CHAT = "sentinel-threat", "apertus-8b"


def find_adapter(explicit: str | None) -> Path | None:
    candidates = [Path(explicit).expanduser()] if explicit else [
        ROOT / "models" / "sentinel-threat-lora", Path("~/Downloads/archive").expanduser()]
    for path in candidates:
        if (path / "adapter_config.json").exists():
            return path
    return None


class Engine:
    def __init__(self, base: Path, adapter: Path | None, dtype: str, device: str | None) -> None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        if device:
            self.device = device
        elif torch.cuda.is_available():
            self.device = "cuda"
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            self.device = "mps"
        else:
            self.device = "cpu"
        torch_dtype = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}[
            dtype if dtype != "auto" else ("float32" if self.device == "cpu" else "bfloat16")]
        LOG.info("loading %s on %s (%s)…", base, self.device, torch_dtype)
        started = time.monotonic()
        self.tokenizer = AutoTokenizer.from_pretrained(str(base))
        import transformers

        dtype_kw = "dtype" if int(transformers.__version__.split(".")[0]) >= 5 else "torch_dtype"
        model = AutoModelForCausalLM.from_pretrained(str(base), low_cpu_mem_usage=True, **{dtype_kw: torch_dtype})
        self.adapter_path, self.adapter_id = adapter, None
        if adapter:
            from peft import PeftModel

            model = PeftModel.from_pretrained(model, str(adapter), adapter_name=THREAT)
            weights = adapter / "adapter_model.safetensors"
            self.adapter_id = hashlib.sha256(weights.read_bytes()).hexdigest()[:12] if weights.exists() else "unknown"
        self.model = model.to(self.device).eval()
        self.base = base
        self.lock = threading.Lock()
        LOG.info("ready in %.0f s (adapter: %s)", time.monotonic() - started, adapter or "none")

    def models(self) -> list[dict]:
        meta = {"base": "swiss-ai/Apertus-8B-Instruct-2509", "device": self.device}
        out = [{"id": CHAT, "object": "model", "owned_by": "swiss-sentinel", "meta": {**meta, "label": "Apertus 8B"}}]
        if self.adapter_path:
            out.insert(0, {"id": THREAT, "object": "model", "owned_by": "swiss-sentinel",
                           "meta": {**meta, "label": "Apertus 8B · TCS fine-tune", "adapter": self.adapter_id}})
        return out

    @staticmethod
    def _flatten(messages: list[dict]) -> list[dict]:
        out = []
        for m in messages:
            content = m.get("content")
            if isinstance(content, list):   # OpenAI "parts": keep the text parts (Apertus 8B reads text only)
                content = "\n".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
            role = m.get("role", "user")
            out.append({"role": role if role in {"system", "user", "assistant"} else "user", "content": content or ""})
        return out

    def generate(self, model_name: str, messages: list[dict], max_tokens: int, temperature: float,
                 want_logprobs: bool, top_n: int) -> dict:
        torch = self.torch
        prompt = self.tokenizer.apply_chat_template(self._flatten(messages), add_generation_prompt=True, tokenize=False)
        inputs = self.tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(self.device)
        kwargs = {"max_new_tokens": max(1, min(int(max_tokens or 400), 2048)), "return_dict_in_generate": True,
                  "output_scores": want_logprobs, "pad_token_id": self.tokenizer.pad_token_id or self.tokenizer.eos_token_id}
        if temperature and temperature > 0.05:
            kwargs.update(do_sample=True, temperature=float(temperature), top_p=0.9)
        else:
            kwargs.update(do_sample=False)
        use_adapter = model_name == THREAT and self.adapter_path is not None
        with self.lock, torch.inference_mode():
            started = time.monotonic()
            if self.adapter_path is not None and not use_adapter:
                with self.model.disable_adapter():
                    out = self.model.generate(**inputs, **kwargs)
            else:
                out = self.model.generate(**inputs, **kwargs)
            elapsed = time.monotonic() - started
        prompt_len = inputs["input_ids"].shape[1]
        new_ids = out.sequences[0][prompt_len:].tolist()
        cfg_eos = getattr(self.model.generation_config, "eos_token_id", None)
        eos = {t for t in ([self.tokenizer.eos_token_id] + (cfg_eos if isinstance(cfg_eos, list) else [cfg_eos])) if t is not None}
        finish = "stop" if new_ids and new_ids[-1] in eos else "length"
        text_ids = [t for t in new_ids if t not in eos]
        text = self.tokenizer.decode(text_ids, skip_special_tokens=True)
        choice: dict = {"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": finish}
        if want_logprobs and out.scores:
            content = []
            for step, scores in enumerate(out.scores[:96]):        # the verdict is written in the first tokens
                if step >= len(new_ids) or new_ids[step] in eos:
                    break
                logp = torch.log_softmax(scores[0].float(), dim=-1)
                top = torch.topk(logp, k=max(1, min(top_n, 10)))
                chosen = new_ids[step]
                content.append({"token": self.tokenizer.decode([chosen]), "logprob": float(logp[chosen]),
                                "top_logprobs": [{"token": self.tokenizer.decode([int(i)]), "logprob": float(v)}
                                                 for v, i in zip(top.values.tolist(), top.indices.tolist())]})
            choice["logprobs"] = {"content": content}
        LOG.info("%s: %d prompt + %d new tokens in %.1f s", model_name, prompt_len, len(new_ids), elapsed)
        return {"id": "chatcmpl-" + uuid.uuid4().hex[:12], "object": "chat.completion", "created": int(time.time()),
                "model": model_name, "choices": [choice],
                "usage": {"prompt_tokens": prompt_len, "completion_tokens": len(new_ids), "total_tokens": prompt_len + len(new_ids)}}


def build_app(engine: Engine, token: str | None):
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    def authorised(request: Request) -> bool:
        return not token or request.headers.get("authorization", "") == f"Bearer {token}"

    async def models(request: Request):
        if not authorised(request):
            return JSONResponse({"error": "unauthorised"}, status_code=401)
        return JSONResponse({"object": "list", "data": engine.models()})

    async def health(request: Request):
        return JSONResponse({"ok": True, "device": engine.device, "adapter": engine.adapter_id,
                             "models": [m["id"] for m in engine.models()]})

    async def completions(request: Request):
        if not authorised(request):
            return JSONResponse({"error": "unauthorised"}, status_code=401)
        try:
            body = await request.json()
        except json.JSONDecodeError:
            return JSONResponse({"error": "invalid JSON"}, status_code=400)
        if body.get("tools"):
            return JSONResponse({"error": {"message": "tools are not supported by this server; use JSON mode"}}, status_code=400)
        name = body.get("model") or CHAT
        if name not in {m["id"] for m in engine.models()}:
            return JSONResponse({"error": {"message": f"unknown model {name}"}}, status_code=404)
        try:
            result = await asyncio.to_thread(engine.generate, name, body.get("messages") or [], body.get("max_tokens", 400),
                                             float(body.get("temperature", 0.0) or 0.0), bool(body.get("logprobs")),
                                             int(body.get("top_logprobs") or 5))
        except Exception as exc:  # noqa: BLE001
            LOG.exception("generation failed")
            return JSONResponse({"error": {"message": f"{type(exc).__name__}: {exc}"}}, status_code=500)
        return JSONResponse(result)

    return Starlette(routes=[Route("/health", health), Route("/v1/models", models),
                             Route("/v1/chat/completions", completions, methods=["POST"])])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default=os.environ.get("APERTUS_BASE", str(ROOT / "apertus-8b")),
                        help="folder with swiss-ai/Apertus-8B-Instruct-2509 (hf download … --local-dir)")
    parser.add_argument("--adapter", default=os.environ.get("APERTUS_ADAPTER"),
                        help="folder with adapter_config.json + adapter_model.safetensors "
                             "(default: models/sentinel-threat-lora, else ~/Downloads/archive)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--dtype", default="auto", choices=["auto", "bfloat16", "float16", "float32"])
    parser.add_argument("--device", default=None, help="cuda | mps | cpu (default: best available)")
    parser.add_argument("--token", default=os.environ.get("AI_SERVER_TOKEN") or None,
                        help="require 'Authorization: Bearer TOKEN' (use it whenever --host is not 127.0.0.1)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    base = Path(args.base).expanduser()
    if not (base / "config.json").exists():
        print(f"Base model not found in {base}.\nDownload it once:  hf download swiss-ai/Apertus-8B-Instruct-2509 --local-dir {base}")
        return 2
    adapter = find_adapter(args.adapter)
    if adapter is None:
        print("TCS adapter not found (models/sentinel-threat-lora or ~/Downloads/archive): serving the base model only.\n"
              "Copy it with:  mkdir -p models && cp -R ~/Downloads/archive models/sentinel-threat-lora")
    if args.host not in {"127.0.0.1", "localhost"} and not args.token:
        print("Refusing to listen on a network interface without --token (the hub sends member reports to this server).")
        return 2
    engine = Engine(base, adapter, args.dtype, args.device)
    import uvicorn

    uvicorn.run(build_app(engine, args.token), host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Single entry point to the Adaption model API. Returns None when no key is set."""
from __future__ import annotations

import base64
import logging
import os
import threading
import time
from datetime import datetime, timezone
from typing import Optional

from . import counter

log = logging.getLogger("gst")

TEXT_MODEL_DEFAULT = "gemma-4-31b-it"
VISION_MODEL_DEFAULT = "gemma-4-26b-a4b-it"  # reads a page about twice as fast as the 31B model, same fields on the sample


def enabled() -> bool:
    return bool(os.environ.get("ADAPTION_API_KEY"))


def text_model() -> str:
    return os.environ.get("ADAPTION_MODEL", TEXT_MODEL_DEFAULT)


def chat_model() -> str:
    """Chat completions serve catalogue models only, not stack ids, so tool calls run on the stack's base model."""
    return os.environ.get("ADAPTION_CHAT_MODEL") or TEXT_MODEL_DEFAULT


def extract_model() -> str:
    return os.environ.get("ADAPTION_EXTRACT_MODEL") or text_model()


def vision_model() -> str:
    return os.environ.get("ADAPTION_VISION_MODEL") or VISION_MODEL_DEFAULT


_spent = {"day": "", "calls": 0}
_lock = threading.Lock()


def _within_budget() -> bool:
    """GST_MODEL_DAILY_MAX model calls a day (UTC); 0 turns the cap off. Per instance unless a shared store is set."""
    cap = int(os.environ.get("GST_MODEL_DAILY_MAX") or 1000)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if cap > 0:
        shared = counter.add(f"gst:model:{today}", 2 * 86400)
        if shared is not None:
            return shared <= cap
    with _lock:
        if _spent["day"] != today:
            _spent.update(day=today, calls=0)
        if cap > 0 and _spent["calls"] >= cap:
            return False
        _spent["calls"] += 1
        return True


_clients: dict = {}
RETRY_PAUSE = 0.7
RETRY_MIN_LEFT = 4.0  # a retry needs at least this much of the caller's timeout still unused


def _client():
    """One client per key and class, shared by all calls; the SDK's own retries stay off, see _run."""
    from adaption import Adaption
    k = (os.environ.get("ADAPTION_API_KEY"), Adaption)
    with _lock:
        if k not in _clients:
            _clients.clear()
            _clients[k] = Adaption(max_retries=0)
        return _clients[k]


def _retryable(exc: Exception) -> bool:
    """429, 5xx and connection failures; auth, bad request and other client errors are not retried."""
    code = getattr(exc, "status_code", None)
    if isinstance(code, int):
        return code == 429 or code >= 500
    return type(exc).__name__ in ("APIConnectionError", "APITimeoutError")


def _run(call, timeout: float):
    """call(timeout) once; one more try in the time that is left when the error is retryable."""
    start = time.monotonic()
    try:
        return call(timeout)
    except Exception as e:
        left = timeout - (time.monotonic() - start) - RETRY_PAUSE
        if not _retryable(e) or left < RETRY_MIN_LEFT:
            raise
    time.sleep(RETRY_PAUSE)
    return call(left)


def complete(instructions: str, prompt: str, image: Optional[tuple[bytes, str]] = None,
             model: Optional[str] = None, max_tokens: int = 1800, timeout: float = 25.0) -> Optional[str]:
    """Run one model call; None if no key or the call fails (callers fall back to rules)."""
    if not enabled() or not _within_budget():
        return None
    try:
        client = _client()
        if image:
            data, mime = image
            url = f"data:{mime};base64,{base64.b64encode(data).decode()}"
            content = [{"type": "input_text", "text": prompt},
                       {"type": "input_image", "image_url": url}]
            payload = [{"role": "user", "content": content}]
            model = model or vision_model()
        else:
            payload = prompt
            model = model or text_model()
        resp = _run(lambda t: client.responses.create(model=model, instructions=instructions, input=payload,
                                                    max_output_tokens=max_tokens, temperature=0.1,
                                                    timeout=t), timeout)
        return (resp.output_text or "").strip() or None
    except Exception:
        log.exception("model call failed")  # no prompt text in the log
        return None


def chat(messages: list[dict], tools: list[dict], model: Optional[str] = None, max_tokens: int = 700,
         timeout: float = 25.0) -> Optional[dict]:
    """One chat-completions turn with function tools: {content, tool_calls[{id, name, arguments}]}, or None."""
    if not enabled() or not _within_budget():
        return None
    try:
        client = _client()
        extra = {"tools": tools} if tools else {}
        resp = _run(lambda t: client.chat.completions.create(
            model=model or chat_model(), messages=messages, max_tokens=max_tokens,
            temperature=0.1, timeout=t, store=False, **extra), timeout)
        m = resp.choices[0].message
        return {"content": m.content, "tool_calls": [
            {"id": c.id, "name": c.function.name, "arguments": c.function.arguments} for c in (m.tool_calls or [])]}
    except Exception:
        log.exception("chat call failed")  # no prompt text in the log
        return None

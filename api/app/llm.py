"""Single entry point to the Adaption model API. Returns None when no key is set."""
from __future__ import annotations

import base64
import logging
import os
from datetime import datetime, timezone
from typing import Optional

log = logging.getLogger("gst")

TEXT_MODEL_DEFAULT = "gemma-4-31b-it"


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
    return os.environ.get("ADAPTION_VISION_MODEL") or text_model()


_spent = {"day": "", "calls": 0}


def _within_budget() -> bool:
    """GST_MODEL_DAILY_MAX model calls a day (UTC, per server instance); 0 turns the cap off."""
    cap = int(os.environ.get("GST_MODEL_DAILY_MAX") or 1000)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if _spent["day"] != today:
        _spent.update(day=today, calls=0)
    if cap > 0 and _spent["calls"] >= cap:
        return False
    _spent["calls"] += 1
    return True


def complete(instructions: str, prompt: str, image: Optional[tuple[bytes, str]] = None,
             model: Optional[str] = None, max_tokens: int = 1800, timeout: float = 25.0) -> Optional[str]:
    """Run one model call; None if no key or the call fails (callers fall back to rules)."""
    if not enabled() or not _within_budget():
        return None
    try:
        from adaption import Adaption
        client = Adaption(max_retries=0)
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
        resp = client.responses.create(model=model, instructions=instructions, input=payload,
                                       max_output_tokens=max_tokens, temperature=0.1,
                                       timeout=timeout)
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
        from adaption import Adaption
        client = Adaption(max_retries=0)
        extra = {"tools": tools} if tools else {}
        resp = client.chat.completions.create(model=model or chat_model(), messages=messages, max_tokens=max_tokens,
                                              temperature=0.1, timeout=timeout, store=False, **extra)
        m = resp.choices[0].message
        return {"content": m.content, "tool_calls": [
            {"id": c.id, "name": c.function.name, "arguments": c.function.arguments} for c in (m.tool_calls or [])]}
    except Exception:
        log.exception("chat call failed")  # no prompt text in the log
        return None

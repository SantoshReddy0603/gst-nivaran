"""Single entry point to the Adaption model API. Returns None when no key is set."""
from __future__ import annotations

import base64
import os
from typing import Optional

TEXT_MODEL_DEFAULT = "gemma-4-31b-it"


def enabled() -> bool:
    return bool(os.environ.get("ADAPTION_API_KEY"))


def text_model() -> str:
    return os.environ.get("ADAPTION_MODEL", TEXT_MODEL_DEFAULT)


def extract_model() -> str:
    return os.environ.get("ADAPTION_EXTRACT_MODEL") or TEXT_MODEL_DEFAULT


def vision_model() -> str:
    return os.environ.get("ADAPTION_VISION_MODEL") or text_model()


def complete(instructions: str, prompt: str, image: Optional[tuple[bytes, str]] = None,
             model: Optional[str] = None, max_tokens: int = 1800, timeout: float = 25.0) -> Optional[str]:
    """Run one model call; None if no key or the call fails (callers fall back to rules)."""
    if not enabled():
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
        return None

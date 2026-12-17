"""Call counters shared by all server instances, kept in a Redis store with a REST API (Upstash or Vercel KV).

Off unless the store's URL and token are set; the callers then count in memory, per instance.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request
from typing import Optional

log = logging.getLogger("gst")
TIMEOUT = 1.5


def _store() -> tuple[str, str]:
    env = os.environ.get
    return ((env("UPSTASH_REDIS_REST_URL") or env("KV_REST_API_URL") or "").rstrip("/"),
            env("UPSTASH_REDIS_REST_TOKEN") or env("KV_REST_API_TOKEN") or "")


def add(key: str, seconds: int) -> Optional[int]:
    """Add one to a counter that is dropped `seconds` after its first use. None: no store, or it did not answer."""
    url, token = _store()
    if not url.startswith("https://") or not token:
        return None
    body = json.dumps([["INCR", key], ["EXPIRE", key, seconds, "NX"]]).encode()
    req = urllib.request.Request(url + "/pipeline", data=body, method="POST", headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return int(json.load(r)[0]["result"])
    except Exception as e:
        log.warning("shared counter did not answer (%s), counting in memory", type(e).__name__)
        return None

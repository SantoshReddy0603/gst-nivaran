"""Create the Adaption stack the live app calls: hosted gemma-4-31b-it, no tools, no agentic memory.

Notices are private data, so the stack has no web search or code execution and keeps no memory.
self_improvement is left off: the SDK does not say what it stores, so it stays out for private notices.
"""
import json
import os
import sys

from adaption import Adaption
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, "..", "api", ".env"))
CARD = os.path.join(HERE, "..", "api", "app", "model_card.json")

c = Adaption()
stack = c.stacks.create(name="gst-nivaran", model="gemma-4-31b-it", tools=[], agentic_memory=False,
                        self_improvement=False, idempotency_key="gst-nivaran-stack-v1")
print("stack_id", stack.id, "model_id", stack.api_model_id, "status", stack.status)
if "--write" in sys.argv:
    card = json.load(open(CARD, encoding="utf-8"))
    card.setdefault("adaption", {})["stack"] = {"id": stack.id, "model_id": stack.api_model_id, "base": "gemma-4-31b-it",
                                                "tools": [], "agentic_memory": False, "self_improvement": False}
    json.dump(card, open(CARD, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

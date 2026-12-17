# llm.py
#
# Thin client for llama.cpp's llama-server. The model runs in that separate
# process; this module only streams completions from its OpenAI-compatible
# endpoint on loopback, authenticated with LLAMA_API_KEY.

import json
from typing import Iterator

import httpx

from config import LLAMA_HOST, LLAMA_PORT, LLAMA_API_KEY, MAX_NEW_TOKENS, TEMPERATURE

_BASE_URL = f"http://{LLAMA_HOST}:{LLAMA_PORT}"
_HEADERS = {"Authorization": f"Bearer {LLAMA_API_KEY}"}
_TIMEOUT = httpx.Timeout(connect=5.0, read=300.0, write=30.0, pool=5.0)


def generate_stream(messages: list, max_new_tokens: int = MAX_NEW_TOKENS) -> Iterator[str]:
    """Yield response text as llama-server streams it."""
    payload = {
        "messages": messages,
        "stream": True,
        "max_tokens": max_new_tokens,
        "temperature": TEMPERATURE,
        # Qwen3/3.5 chat templates: answer directly, skip the thinking block.
        "chat_template_kwargs": {"enable_thinking": False},
    }
    with httpx.stream("POST", f"{_BASE_URL}/v1/chat/completions",
                      json=payload, headers=_HEADERS, timeout=_TIMEOUT) as res:
        res.raise_for_status()
        for line in res.iter_lines():
            if not line.startswith("data: "):
                continue
            data = line[len("data: "):]
            if data == "[DONE]":
                break
            delta = json.loads(data)["choices"][0].get("delta", {})
            text = delta.get("content")
            if text:
                yield text


def server_ready() -> bool:
    try:
        return httpx.get(f"{_BASE_URL}/health", timeout=2.0).status_code == 200
    except httpx.HTTPError:
        return False

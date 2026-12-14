from __future__ import annotations

import json
import urllib.error
import urllib.request

from .config import OLLAMA_MODEL, OLLAMA_URL

SYSTEM_PROMPT = (
    "You are a video prompt engineer for a short-film generator. "
    "Rewrite the user's scene as one vivid, camera-aware paragraph under 60 words. "
    "Include shot type, subject action, lighting and mood, and keep it consistent "
    "with the previous scene of the film. Reply with the prompt only, no preamble."
)


class EnhancerUnavailable(RuntimeError):
    """Raised when the local Ollama server cannot be reached."""


def enhance_prompt(prompt: str, style: str = "cinematic") -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": f"Style: {style}. Scene: {prompt}",
        "system": SYSTEM_PROMPT,
        "stream": False,
        "options": {"temperature": 0.7, "num_predict": 140},
    }
    request = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise EnhancerUnavailable(
            f"Ollama is not reachable at {OLLAMA_URL} ({exc}). "
            "Install Ollama and run: ollama pull llama3.2"
        ) from exc

    text = (data.get("response") or "").strip()
    if not text:
        raise EnhancerUnavailable("Ollama returned an empty response")
    return " ".join(text.split())

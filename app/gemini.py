"""Minimal Gemini API client (standard library only). The key never reaches the browser."""
import json
from collections.abc import Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from . import config

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiError(Exception):
    """A message that is safe to show to the user."""


def _explain(error: HTTPError) -> str:
    try:
        detail = json.load(error)["error"]["message"][:300]
    except Exception:
        detail = ""
    if error.code == 429:
        return "Free-tier limit reached. Wait a minute, or try again tomorrow."
    if error.code == 404:
        return f"Model '{config.GEMINI_MODEL}' is not available. Change GEMINI_MODEL in .env."
    return f"Gemini error {error.code}. {detail}".strip()


def stream_reply(history: list[tuple[str, str]]) -> Iterator[str]:
    """history = [(role, text), ...] with role 'user' or 'model'. Yields the answer in pieces."""
    body = {"contents": [{"role": role, "parts": [{"text": text}]} for role, text in history]}
    # Only Gemini 3 and newer accept a thinking level.
    if config.GEMINI_THINKING != "default" and config.GEMINI_MODEL.startswith(("gemini-3", "gemini-4")):
        body["generationConfig"] = {"thinkingConfig": {"thinkingLevel": config.GEMINI_THINKING}}
    request = Request(
        f"{BASE}/{quote(config.GEMINI_MODEL, safe='')}:streamGenerateContent?alt=sse",
        data=json.dumps(body).encode(),
        headers={"x-goog-api-key": config.GEMINI_API_KEY, "Content-Type": "application/json"},
    )
    got_text, reason = False, ""
    try:
        with urlopen(request, timeout=90) as response:
            for raw in response:  # server-sent events: "data: {json}"
                line = raw.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                chunk = json.loads(line[5:])
                if "error" in chunk:
                    raise GeminiError(str(chunk["error"].get("message", "Gemini error"))[:300])
                reason = chunk.get("promptFeedback", {}).get("blockReason", reason)
                for candidate in chunk.get("candidates", [])[:1]:
                    reason = candidate.get("finishReason", reason)
                    for part in candidate.get("content", {}).get("parts", []):
                        if part.get("text") and not part.get("thought"):
                            got_text = True
                            yield part["text"]
    except HTTPError as error:
        raise GeminiError(_explain(error)) from None
    except (URLError, TimeoutError, ConnectionError):
        raise GeminiError("Could not reach Gemini. Check your internet connection.") from None
    except ValueError:
        raise GeminiError("Gemini sent an unreadable answer. Try again.") from None
    if not got_text:
        raise GeminiError(f"Gemini returned no text ({reason or 'unknown reason'}).")
    if reason and reason != "STOP":
        raise GeminiError(f"The answer was cut off ({reason}).")
